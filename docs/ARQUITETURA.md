# Arquitetura do SupportHub

Este documento descreve a arquitetura da solução com diagramas **UML**.
Os diagramas abaixo estão em **Mermaid** (o GitHub desenha automaticamente) e
também em **PlantUML** na pasta [`docs/uml/`](uml/) (componentes, implantação,
sequência e classes) — para gerar PNG, abra o `.puml` em
<https://www.plantuml.com/plantuml> ou use a extensão PlantUML do VS Code.

---

## 1. Diagrama de componentes

```mermaid
flowchart LR
    Cliente([Cliente]):::actor
    Agente([Agente de suporte]):::actor

    subgraph Borda
      FE["frontend<br/>Nginx 1.27<br/>UI + API Gateway"]
    end

    subgraph Microsservicos["Microsserviços (Python 3.12 + FastAPI)"]
      TS["ticket-service<br/>/tickets"]
      KB["kb-service<br/>/articles /search"]
      CB["chatbot-service<br/>/chat"]
      NW["notification-worker"]
    end

    subgraph Dados
      DBT[("PostgreSQL<br/>tickets_db")]
      DBK[("PostgreSQL<br/>kb_db")]
      R[["Redis<br/>fila de eventos + sessões"]]
    end

    subgraph Observabilidade
      P["Prometheus"]
      G["Grafana"]
    end

    MAIL["Mailpit (SMTP)"]

    Cliente --> FE
    Agente --> FE
    FE -- /api/tickets --> TS
    FE -- /api/kb --> KB
    FE -- /api/chat --> CB
    CB -- busca artigo --> KB
    CB -- abre chamado --> TS
    CB -- sessão --> R
    TS --> DBT
    KB --> DBK
    TS -- LPUSH evento --> R
    NW -- BRPOP evento --> R
    NW -- SMTP --> MAIL
    P -. scrape /metrics .-> TS & KB & CB & NW
    G -- PromQL --> P

    classDef actor fill:#fff,stroke:#333
```

| Componente | Imagem | Responsabilidade |
|---|---|---|
| **frontend** | `nginx:1.27-alpine` (Docker Hub) + arquivos estáticos | Interface web e *API Gateway* (reverse proxy) |
| **ticket-service** | `python:3.12-slim` + FastAPI | Chamados, comentários, triagem automática de prioridade, distribuição round-robin |
| **kb-service** | `python:3.12-slim` + FastAPI | Portal de autoatendimento: artigos, busca por relevância, feedback |
| **chatbot-service** | `python:3.12-slim` + FastAPI | Chat ao vivo com bot: responde com a base de conhecimento ou escala para humano |
| **notification-worker** | `python:3.12-slim` | Consome eventos do Redis e envia e-mails |
| **postgres** | `postgres:16-alpine` | Persistência (um banco lógico por serviço) |
| **redis** | `redis:7-alpine` | Fila de eventos, sessões do chat, contador global do round-robin |
| **mailpit** | `axllent/mailpit` | Servidor SMTP de testes com interface web |
| **prometheus** | `prom/prometheus:v2.54.1` | Coleta de métricas |
| **grafana** | `grafana/grafana:11.2.0` | Dashboards |

---

## 2. Diagrama de implantação (Kubernetes)

```mermaid
flowchart TB
    U([Usuário]) -->|NodePort 30080 / Ingress| SFE

    subgraph K8s["Cluster Kubernetes · namespace supporthub"]
      direction TB
      CM[/ConfigMap supporthub-config/]
      SEC[/Secret supporthub-secrets/]
      HPA{{"HPA · CPU 70%"}}

      SFE[Service frontend] --> DFE["Deployment frontend<br/>2..4 pods"]
      DFE --> STS[Service ticket-service] --> DTS["Deployment ticket-service<br/>2..6 pods"]
      DFE --> SKB[Service kb-service] --> DKB["Deployment kb-service<br/>2..6 pods"]
      DFE --> SCB[Service chatbot-service] --> DCB["Deployment chatbot-service<br/>2..8 pods"]
      DNW["Deployment notification-worker<br/>1 pod"]

      DTS & DKB --> SPG[Service postgres headless] --> PG[("StatefulSet postgres<br/>PVC 1Gi")]
      DTS & DCB & DNW --> SR[Service redis] --> RD[["Deployment redis"]]
      DNW --> SM[Service mailpit] --> MP["Deployment mailpit"]

      PR["Deployment prometheus<br/>kubernetes_sd"] -. scrape pods anotados .-> DTS & DKB & DCB & DNW
      GR["Deployment grafana"] --> PR

      HPA -. escala .-> DFE & DTS & DKB & DCB
      CM -. envFrom .-> DTS & DKB & DCB & DNW
      SEC -. secretKeyRef .-> DTS & DKB & PG
    end
```

**Decisões principais**

* **Deployments stateless + HPA** para os serviços de aplicação: nenhum guarda
  estado em memória (sessões do chat e contador do round-robin ficam no Redis),
  então qualquer réplica atende qualquer requisição e o HPA pode criar/remover
  pods livremente.
* **StatefulSet + PersistentVolumeClaim** para o PostgreSQL: identidade estável
  e disco que sobrevive à recriação do pod.
* **Readiness vs. liveness**: `/ready` verifica dependências (banco/Redis) e tira
  o pod do balanceamento se algo cair; `/health` só indica se o processo está
  vivo (se falhar, o Kubernetes reinicia o container).
* **RollingUpdate com `maxUnavailable: 0`**: atualizações sem indisponibilidade.
* **ConfigMap e Secret** separam configuração de código (12-factor app).
* **Service discovery do Prometheus**: pods com a anotação
  `prometheus.io/scrape: "true"` são coletados automaticamente, inclusive os
  criados pelo HPA.

---

## 3. Diagrama de sequência — chat que vira chamado

```mermaid
sequenceDiagram
    autonumber
    actor C as Cliente
    participant FE as frontend (Nginx)
    participant CB as chatbot-service
    participant KB as kb-service
    participant TS as ticket-service
    participant R as Redis
    participant NW as notification-worker
    participant M as Mailpit

    C->>FE: POST /api/chat "erro ao exportar PDF"
    FE->>CB: POST /chat
    CB->>R: GET sessão
    CB->>KB: GET /search?q=...
    KB-->>CB: lista vazia (score abaixo de 0.5)
    CB->>R: SET sessão (pending_question)
    CB-->>C: "Não encontrei. Abrir chamado? (sim/não)"

    C->>FE: POST /api/chat "sim"
    FE->>CB: POST /chat
    CB->>TS: POST /tickets (canal=chat + histórico)
    TS->>TS: classify_priority() / pick_agent()
    TS->>R: INCR round-robin
    TS->>TS: INSERT no PostgreSQL
    TS->>R: LPUSH ticket.created
    TS-->>CB: 201 {id: 42}
    CB-->>C: "Abri o chamado #42"

    Note over NW,R: processamento assíncrono
    NW->>R: BRPOP ticket_events
    R-->>NW: ticket.created
    NW->>M: e-mail para o cliente
    NW->>M: e-mail para o agente
```

---

## 4. Diagrama de classes (domínio)

```mermaid
classDiagram
    direction LR
    class Ticket {
      +int id
      +str subject
      +str description
      +str customer_name
      +str customer_email
      +str channel
      +str status
      +str priority
      +str assigned_to
      +datetime created_at
      +datetime updated_at
      +datetime resolved_at
    }
    class Comment {
      +int id
      +int ticket_id
      +str author
      +str body
      +bool is_internal
      +datetime created_at
    }
    class Article {
      +int id
      +str title
      +str category
      +str tags
      +str content
      +int views
      +int helpful_yes
      +int helpful_no
    }
    class ChatSession {
      <<Redis TTL 30min>>
      +list history
      +str pending_question
      +str customer_name
      +str customer_email
    }
    class Event {
      <<JSON na fila Redis>>
      +str type
      +datetime timestamp
      +dict data
    }
    class Notification {
      +str to
      +str subject
      +str body
    }
    Ticket "1" *-- "0..*" Comment
    ChatSession ..> Article : consulta via REST
    ChatSession ..> Ticket : cria via REST
    Ticket ..> Event : publica
    Event ..> Notification : build_notifications()
```

---

## 5. Observabilidade

Os três pilares cobertos:

| Pilar | Como | Onde ver |
|---|---|---|
| **Métricas** | `prometheus_client` em cada serviço, endpoint `/metrics` | Prometheus / Grafana |
| **Logs** | JSON estruturado na saída padrão (`service`, `level`, `message`) | `docker compose logs` / `kubectl logs` |
| **Health checks** | `/health` (liveness) e `/ready` (readiness) | `docker compose ps`, `kubectl get pods` |

Métricas expostas:

* Técnicas (todas as APIs): `http_requests_total`, `http_request_duration_seconds`,
  `process_cpu_seconds_total`, `process_resident_memory_bytes`.
* Negócio:
  `helpdesk_tickets_created_total{priority,channel}`,
  `helpdesk_tickets_by_status{status}`,
  `helpdesk_ticket_resolution_seconds`,
  `helpdesk_kb_searches_total{found}`,
  `helpdesk_chat_outcomes_total{outcome}`,
  `helpdesk_notifications_total{type,result}`,
  `helpdesk_events_queue_size`, `helpdesk_events_dlq_size`.

O dashboard **"SupportHub - Visão geral"** (`infra/grafana/dashboards/supporthub.json`)
é carregado automaticamente e mostra: instâncias no ar, réplicas por serviço,
taxa de erros, requisições/s, latência p95, CPU, fila de eventos, chamados
abertos, % de perguntas resolvidas pelo bot, chamados por status/prioridade e
e-mails enviados.

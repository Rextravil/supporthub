# SupportHub — SaaS de Suporte ao Cliente

Trabalho Final — **Soluções de Tecnologia / DevOps**

Aplicação de **help desk** construída em **microsserviços**, empacotada em
**Docker**, preparada para **escalabilidade no Kubernetes** (HPA) e com
**observabilidade** (Prometheus + Grafana + logs estruturados + health checks).

## 👥 Integrantes

| Nome |
|---|
| João Maia Reis |
| Pedro Maia Reis |

## 📌 Projeto selecionado

**Opção 1 — SaaS de suporte ao cliente.** A solução reúne em uma só plataforma
os três itens propostos no enunciado:

| Item do enunciado | Como foi implementado | Microsserviço |
|---|---|---|
| **Software de help desk** | Abertura e gestão de chamados, comentários, notas internas, painel do agente; **automação**: triagem automática de prioridade por palavras‑chave e distribuição round‑robin entre agentes; e‑mails automáticos a cada mudança | `ticket-service` + `notification-worker` |
| **Chat ao vivo e chatbot** | Chat em que um bot responde usando a base de conhecimento; se não souber, oferece abrir chamado (com o histórico da conversa) para um atendente humano | `chatbot-service` |
| **Portal de autoatendimento** | Central de ajuda com artigos/FAQ, busca por relevância e feedback "este artigo ajudou?" | `kb-service` |

## 💡 Motivos da escolha

1. **Encaixa naturalmente em microsserviços.** Help desk, base de conhecimento,
   chatbot e notificações são domínios independentes, com bancos e ciclos de
   vida próprios — exatamente o cenário que o trabalho quer explorar
   ("o processo de configuração da aplicação em um ambiente de microsserviços
   é o principal objetivo").
2. **Mostra comunicação síncrona e assíncrona.** O chatbot chama outros
   serviços via REST (síncrono), e o envio de e‑mails acontece por fila no
   Redis (assíncrono) — dois padrões importantes em DevOps.
3. **Tem perfis de carga diferentes, o que justifica escalar.** O chat e o
   portal recebem muito mais acessos que o painel do agente; com HPA cada
   serviço escala de forma independente.
4. **Observabilidade com significado de negócio.** Além de métricas técnicas
   (latência, erros, CPU), dá para medir indicadores reais de suporte:
   chamados abertos, % de perguntas resolvidas pelo bot, tempo de resolução.
5. **Alto potencial de lucro** (classificação do próprio enunciado) e um
   problema real que toda empresa online tem.

---

## 🏗️ Arquitetura

```mermaid
flowchart LR
    U([Cliente / Agente]) --> FE["frontend<br/>Nginx: UI + API Gateway"]
    FE -- /api/tickets --> TS[ticket-service]
    FE -- /api/kb --> KB[kb-service]
    FE -- /api/chat --> CB[chatbot-service]
    CB --> KB
    CB --> TS
    TS --> PG[(PostgreSQL)]
    KB --> PG
    TS -- eventos --> R[[Redis]]
    CB -- sessões --> R
    R --> NW[notification-worker] --> M[Mailpit SMTP]
    P[Prometheus] -. /metrics .-> TS & KB & CB & NW
    G[Grafana] --> P
```

Diagramas UML completos (componentes, implantação no Kubernetes, sequência e
classes): **[docs/ARQUITETURA.md](docs/ARQUITETURA.md)** e fontes PlantUML em
**[docs/uml/](docs/uml/)**.

### Tecnologias

| Camada | Tecnologia (imagem Docker Hub) |
|---|---|
| Código | **Python 3.12** + FastAPI + SQLAlchemy (`python:3.12-slim`) |
| Gateway / UI | Nginx (`nginx:1.27-alpine`) + HTML/CSS/JS |
| Banco | PostgreSQL (`postgres:16-alpine`) — um banco lógico por serviço |
| Fila / cache | Redis (`redis:7-alpine`) |
| E‑mail (testes) | Mailpit (`axllent/mailpit`) |
| Métricas | Prometheus (`prom/prometheus:v2.54.1`) |
| Dashboards | Grafana (`grafana/grafana:11.2.0`) |
| Orquestração | Docker Compose (dev) e Kubernetes (produção / escala) |
| CI | GitHub Actions (testes, build das imagens, validação dos YAML) |

---

## 📁 Estrutura do repositório

```
supporthub/
├── README.md                      ← este arquivo
├── docker-compose.yml             ← ambiente completo em Docker
├── .env.example                   ← variáveis opcionais
├── services/
│   ├── ticket-service/            ← chamados (FastAPI + PostgreSQL + Redis)
│   ├── kb-service/                ← base de conhecimento (FastAPI + PostgreSQL)
│   ├── chatbot-service/           ← chat/bot (FastAPI + Redis + HTTP)
│   └── notification-worker/       ← consumidor da fila de eventos (SMTP)
│       (cada um com Dockerfile, requirements.txt, app/ e tests/)
├── frontend/                      ← index.html, app.js, style.css, nginx.conf, Dockerfile
├── infra/
│   ├── postgres/init.sql          ← cria tickets_db e kb_db
│   ├── prometheus/prometheus.yml  ← scrape com descoberta por DNS
│   └── grafana/                   ← datasource + dashboard provisionados
├── k8s/
│   ├── 00-namespace-config.yaml   ← Namespace, ConfigMap, Secret
│   ├── 01-data.yaml               ← PostgreSQL (StatefulSet+PVC), Redis, Mailpit
│   ├── 02-services.yaml           ← Deployments + Services dos microsserviços
│   ├── 03-autoscaling.yaml        ← HPA + PodDisruptionBudget
│   ├── 04-ingress.yaml            ← Ingress (opcional)
│   ├── 05-monitoring.yaml         ← Prometheus (RBAC + service discovery) e Grafana
│   └── load-test/                 ← gerador de carga para demonstrar o HPA
├── scripts/                       ← deploy no k8s, tráfego de demo, teste de carga
├── docs/                          ← arquitetura UML + guia de apresentação
└── .github/workflows/ci.yml       ← pipeline de CI
```

---

## 🚀 Como executar — Docker Compose

Pré‑requisito: **Docker Desktop** instalado e aberto.

```bash
docker compose up -d --build
docker compose ps          # aguarde todos ficarem "healthy"/"running"
```

| O quê | Endereço |
|---|---|
| **Aplicação** (portal, chat, abrir chamado, painel do agente) | http://localhost:8080 |
| **Grafana** (usuário `admin`, senha `admin`) | http://localhost:3000 |
| **Prometheus** | http://localhost:9090 (Status → Targets) |
| **Mailpit** (e‑mails enviados pelo sistema) | http://localhost:8025 |
| Swagger de cada API | suba com `docker compose -f docker-compose.yml -f docker-compose.debug.yml up -d` → http://localhost:8001/docs, :8002/docs, :8003/docs |

Gerar dados de demonstração (PowerShell):

```powershell
.\scripts\demo-traffic.ps1
```

**Escalar horizontalmente no Compose** (o Nginx e o Prometheus enxergam as réplicas):

```bash
docker compose up -d --scale ticket-service=3 --scale chatbot-service=2
```

Parar: `docker compose down` (ou `docker compose down -v` para apagar os dados).

---

## ☸️ Como executar — Kubernetes

Pré‑requisitos: um cluster local — **Docker Desktop** com Kubernetes ativado
(*Settings → Kubernetes → Enable Kubernetes*) **ou** **minikube** — e o `kubectl`.

O HPA precisa do **metrics-server**:

```bash
# minikube
minikube addons enable metrics-server
# Docker Desktop
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch deployment metrics-server -n kube-system --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
```

Deploy (constrói as imagens, cria os ConfigMaps do Grafana e aplica tudo):

```powershell
.\scripts\k8s-deploy.ps1            # Docker Desktop
.\scripts\k8s-deploy.ps1 -Minikube  # minikube
```
(Linux/macOS: `./scripts/k8s-deploy.sh` ou `./scripts/k8s-deploy.sh --minikube`)

| O quê | Docker Desktop | minikube |
|---|---|---|
| Aplicação | http://localhost:30080 | `http://$(minikube ip):30080` |
| Grafana | http://localhost:30030 | `:30030` |
| Prometheus | http://localhost:30090 | `:30090` |
| Mailpit | http://localhost:30025 | `:30025` |

> ⚠️ **Memória:** o cluster precisa de pelo menos **4 GB** (recomendado 6 GB)
> para o HPA ter espaço de criar réplicas. No Docker Desktop:
> *Settings → Resources → Memory*. Com ~2 GB o servidor da API do Kubernetes
> fica sem memória ("TLS handshake timeout") e pods ficam em `Pending`.
>
> ⚠️ **Cluster do tipo `kind`** (padrão do Docker Desktop recente): os NodePorts
> **não** ficam acessíveis no `localhost`. Use o túnel:
> ```powershell
> .\scripts\k8s-port-forward.ps1
> ```
> e acesse http://localhost:8080 (app), :3000 (Grafana), :9090 (Prometheus) e
> :8025 (Mailpit). Não rode ao mesmo tempo que o Docker Compose (mesmas portas).

Comandos úteis:

```bash
kubectl -n supporthub get pods,svc,hpa
kubectl -n supporthub logs -f deploy/ticket-service
kubectl -n supporthub describe hpa chatbot-service
kubectl -n supporthub port-forward svc/ticket-service 8001:8000   # Swagger em http://localhost:8001/docs
kubectl -n supporthub rollout restart deploy/kb-service            # rolling update sem downtime
kubectl -n supporthub scale deploy/ticket-service --replicas=4     # escala manual
```

### Demonstrando o autoscaling (HPA)

```powershell
.\scripts\k8s-load-test.ps1          # sobe 4 pods busybox gerando carga
kubectl -n supporthub get hpa -w     # veja TARGETS subir e REPLICAS aumentar
.\scripts\k8s-load-test.ps1 -Stop    # para a carga; em ~2 min as réplicas voltam a 2
```

No Grafana, o painel **"Réplicas por serviço"** mostra os novos pods entrando
no monitoramento automaticamente.

Remover tudo: `kubectl delete namespace supporthub`.

---

## 🔌 APIs

Cada serviço tem documentação interativa automática (Swagger) em `/docs`.

| Serviço | Endpoint | Descrição |
|---|---|---|
| ticket-service | `POST /tickets` | Abre chamado (prioridade e agente automáticos) |
| | `GET /tickets?status=&priority=&q=` | Lista com filtros |
| | `GET /tickets/stats` | Totais por status, prioridade e agente |
| | `GET /tickets/{id}` | Detalhe com comentários |
| | `PATCH /tickets/{id}` | Muda status/prioridade/agente |
| | `POST /tickets/{id}/comments` | Resposta ou nota interna |
| kb-service | `GET /articles`, `GET /articles/{id}` | Lista / lê artigo (conta visualização) |
| | `POST/PUT/DELETE /articles` | CRUD de artigos |
| | `GET /search?q=` | Busca por relevância (score 0–1) |
| | `POST /articles/{id}/feedback` | "Este artigo ajudou?" |
| chatbot-service | `POST /chat` | Envia mensagem e recebe resposta do bot |
| todos | `GET /health`, `GET /ready`, `GET /metrics` | Liveness, readiness e métricas |

Pelo gateway (porta 8080/30080) os caminhos ficam: `/api/tickets…`, `/api/kb/…`, `/api/chat`.

---

## 📈 Observabilidade

* **Métricas** técnicas e de negócio em `/metrics` de cada serviço, coletadas
  pelo Prometheus (no Kubernetes, por *service discovery* de pods anotados).
* **Dashboard Grafana provisionado automaticamente**: instâncias no ar,
  réplicas, req/s, latência p95, taxa de erros 5xx, CPU, fila de eventos,
  chamados por status/prioridade, % de perguntas resolvidas pelo bot, e‑mails.
* **Logs** estruturados em JSON (`docker compose logs` / `kubectl logs`).
* **Health checks**: `HEALTHCHECK` nos Dockerfiles; `livenessProbe` e
  `readinessProbe` no Kubernetes.

Detalhes em [docs/ARQUITETURA.md](docs/ARQUITETURA.md#5-observabilidade).

## 🧪 Testes e CI

Testes unitários das regras de negócio (triagem de prioridade, round‑robin,
algoritmo de busca, intenções do chatbot, montagem de e‑mails):

```bash
cd services/ticket-service && pip install -r requirements.txt pytest && python -m pytest -v
```

O GitHub Actions (`.github/workflows/ci.yml`) roda os testes dos 4 serviços,
constrói todas as imagens e valida os manifests do Kubernetes a cada push.

## 🔐 Observações de segurança

* Containers rodam como **usuário sem privilégios** (UID 10001).
* Senhas ficam em **Secret** (Kubernetes) / `.env` (Compose, fora do Git).
* As senhas presentes nos arquivos são **apenas para ambiente acadêmico/local**.

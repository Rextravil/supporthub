# Guia de apresentação (uso interno da equipe)

> O enunciado avisa: *"Toda a configuração da aplicação no Docker e no
> Kubernetes é de responsabilidade do grupo e será tema de questionamento na
> apresentação."* Este guia resume o roteiro da demo e as perguntas mais
> prováveis, com respostas curtas.

## Divisão sugerida da fala

| Parte | Quem | Tempo |
|---|---|---|
| Problema, escolha do projeto, arquitetura (diagramas UML) | João | ~4 min |
| Demo da aplicação (portal → chat → chamado → e‑mail → painel) | Pedro | ~4 min |
| Docker / Docker Compose (Dockerfile, compose, escala) | João | ~3 min |
| Kubernetes (manifests, probes, HPA ao vivo) | Pedro | ~4 min |
| Observabilidade (Grafana, Prometheus, logs) | João | ~2 min |
| Perguntas | os dois | — |

## Roteiro da demo (deixe tudo rodando ANTES de começar)

1. `http://localhost:8080` → **Central de ajuda**: buscar "esqueci minha senha", abrir artigo, clicar 👍.
2. **Chat**: digitar "oi" → "como cancelo minha assinatura" (bot responde com artigo) →
   "erro ao exportar PDF" (bot não sabe) → "sim" (abre chamado).
3. **Abrir chamado** com o assunto "Sistema fora do ar" → mostrar que a prioridade virou **urgente** sozinha.
4. **Mailpit** (`:8025`) → mostrar os e‑mails do cliente e do agente.
5. **Painel do agente** → abrir o chamado, responder, mudar status para "Resolvido" → novo e‑mail no Mailpit.
6. **Grafana** (`:3000`) → dashboard com os números mudando.
7. Kubernetes: `kubectl -n supporthub get pods,hpa` → rodar `.\scripts\k8s-load-test.ps1`
   → mostrar `kubectl -n supporthub get hpa -w` criando réplicas e o Grafana
   ("Réplicas por serviço") acompanhando.

---

## Perguntas prováveis

### Docker

**O que é uma imagem e o que é um container?**
Imagem é o pacote imutável (sistema base + dependências + código), construído a
partir do Dockerfile. Container é uma instância em execução dessa imagem.

**Explique o Dockerfile de vocês.**
`FROM python:3.12-slim` (imagem oficial do Docker Hub, enxuta) → copia
`requirements.txt` e roda `pip install` **antes** de copiar o código, para
aproveitar o **cache de camadas** (se só o código mudar, as dependências não são
reinstaladas) → copia `app/` → cria um usuário sem privilégios (`USER 10001`) →
`EXPOSE 8000` → `HEALTHCHECK` chamando `/health` → `CMD uvicorn ...`.

**Por que `python:3.12-slim` e não `python:3.12`?**
A imagem slim é bem menor (menos download, menos superfície de ataque) e tem o
necessário para rodar o `psycopg2-binary`.

**Para que serve o `.dockerignore`?**
Evita mandar para o build arquivos desnecessários (testes, cache do Python),
deixando o build mais rápido e a imagem menor.

**Como os containers se comunicam no Compose?**
O Compose cria uma rede bridge própria com DNS interno: cada serviço é
encontrado pelo nome (`postgres`, `redis`, `ticket-service`...).

**O que faz o `depends_on` com `condition: service_healthy`?**
Só inicia o serviço depois que o healthcheck da dependência passa (ex.: o
ticket-service espera o PostgreSQL responder `pg_isready`). Mesmo assim o
código tem *retry* (`wait_for_db`), porque em produção a ordem não é garantida.

**Onde ficam os dados? E se eu der `docker compose down`?**
Em **volumes nomeados** (`pgdata`, `redisdata`, `grafanadata`). `down` mantém os
volumes; só `down -v` apaga.

**Como escalar no Compose?**
`docker compose up -d --scale ticket-service=3`. Funciona porque os serviços
não publicam porta no host (só o gateway publica) e o DNS do Docker devolve os
IPs de todas as réplicas — o Nginx distribui as requisições e o Prometheus
(`dns_sd_configs`) passa a coletar das 3.

**Como o banco de cada serviço é criado?**
O `infra/postgres/init.sql` é montado em `/docker-entrypoint-initdb.d/`; a
imagem oficial do PostgreSQL executa esse script na primeira inicialização,
criando `tickets_db` e `kb_db`. As tabelas são criadas pelo próprio serviço
(SQLAlchemy `create_all`).

### Kubernetes

**Qual a diferença entre Pod, Deployment e Service?**
*Pod* = menor unidade (um ou mais containers). *Deployment* = garante N réplicas
do pod e faz rolling update. *Service* = IP/DNS fixo que balanceia entre os pods
(os pods mudam de IP o tempo todo).

**Por que o PostgreSQL é StatefulSet e os outros são Deployment?**
Banco tem estado: o StatefulSet dá nome estável (`postgres-0`) e um
**PersistentVolumeClaim** próprio que sobrevive à recriação do pod. Os
microsserviços são **stateless**, então Deployment basta e eles podem escalar.

**Por que os serviços são stateless? Onde fica o estado?**
Sessões do chat e o contador do round‑robin ficam no **Redis**; chamados e
artigos no **PostgreSQL**. Assim qualquer réplica atende qualquer requisição —
pré‑requisito para o HPA funcionar.

**Como funciona o HPA de vocês?**
`autoscaling/v2`, métrica de CPU com alvo de **70% do `requests.cpu`**. Ex.: o
ticket-service pede 100m de CPU; se a média passar de 70m, o HPA cria réplicas
(mín. 2, máx. 6). Depende do **metrics-server**. O `scaleDown` tem janela de
estabilização de 120 s para não ficar oscilando.

**Por que precisa de `resources.requests`?**
O HPA calcula a % de uso em relação ao *request*; sem ele não há como calcular.
Também serve para o scheduler decidir em que nó o pod cabe. O *limit* impede um
pod de consumir o nó inteiro.

**Diferença entre liveness e readiness probe?**
*Readiness* (`/ready`) — "posso receber tráfego?": checa banco/Redis; se falhar,
o pod sai do Service, mas não é reiniciado. *Liveness* (`/health`) — "estou
vivo?": se falhar, o kubelet **reinicia** o container.

**Como vocês fazem deploy sem derrubar o sistema?**
`RollingUpdate` com `maxUnavailable: 0` e `maxSurge: 1`: sobe um pod novo,
espera ficar *ready*, e só então derruba um antigo. Somado às readiness probes,
o usuário não vê erro. (`kubectl rollout restart` / `rollout undo` para voltar.)

**ConfigMap x Secret?**
ConfigMap = configuração comum (URLs, nível de log, lista de agentes). Secret =
dados sensíveis (senha do banco), guardados em base64 e com controle de acesso
separado. Ambos viram variáveis de ambiente nos pods — o mesmo código roda em
qualquer ambiente (princípio *12‑factor*).

**Como o frontend acessa a API no cluster?**
O Nginx faz *reverse proxy* para `ticket-service:8000`, `kb-service:8000`,
`chatbot-service:8000` — nomes dos **Services**, resolvidos pelo DNS do cluster
(CoreDNS). Por isso o mesmo `nginx.conf` funciona no Compose e no Kubernetes.

**Como o usuário acessa de fora?**
`Service` do tipo **NodePort** (30080) e, opcionalmente, **Ingress**
(`supporthub.local`) se houver Ingress Controller.

**E o PodDisruptionBudget?**
Garante pelo menos 1 pod do ticket-service e do chatbot no ar durante
manutenções voluntárias (ex.: `kubectl drain` de um nó).

**Como as imagens chegam no cluster?**
Construímos com `docker compose build` (tags `supporthub/<serviço>:1.0.0`). No
Docker Desktop o Kubernetes usa o mesmo Docker, então enxerga as imagens; no
minikube carregamos com `minikube image load`. `imagePullPolicy: IfNotPresent`
evita tentar baixar do Docker Hub. Em produção publicaríamos num registry
(Docker Hub / GHCR) pela pipeline de CI.

### Observabilidade

**Como o Prometheus descobre os pods novos criados pelo HPA?**
`kubernetes_sd_configs` com `role: pod`: o Prometheus consulta a API do
Kubernetes (por isso existe ServiceAccount + Role com `list/watch` em pods) e
coleta os pods com a anotação `prometheus.io/scrape: "true"`, usando a porta e o
caminho das anotações.

**Quais métricas vocês expõem?**
Técnicas: requisições por rota/status (`http_requests_total`), latência
(`http_request_duration_seconds`, usado para o p95), CPU/memória do processo.
Negócio: chamados criados por prioridade/canal, chamados por status, tempo de
resolução, buscas com/sem resultado, desfecho do chat (respondido pelo bot,
escalado, sem resposta), e‑mails enviados/falhos, tamanho da fila e da DLQ.

**Por que o rótulo `path` usa `/tickets/{ticket_id}` e não `/tickets/42`?**
Para evitar **explosão de cardinalidade**: cada valor de rótulo cria uma série
temporal nova no Prometheus.

**Como o Grafana é configurado?**
Por **provisioning**: a datasource e o dashboard (JSON) são arquivos do
repositório montados no container (Compose) ou via ConfigMap (Kubernetes). Nada
é configurado à mão — infraestrutura como código.

**E os logs?**
JSON estruturado na saída padrão (boa prática para containers). Consultamos com
`docker compose logs` / `kubectl logs`; num ambiente maior bastaria adicionar
Loki/Promtail ou EFK, sem mudar o código.

### Arquitetura / código

**Por que uma fila (Redis) para os e‑mails?**
Desacoplamento: abrir um chamado não espera o SMTP. Se o servidor de e‑mail cair,
os chamados continuam funcionando; os eventos com falha vão para a
**dead-letter queue** (`helpdesk:ticket_events:dlq`).

**Como o chatbot decide se responde?**
Busca no kb-service; a busca devolve um *score* de 0 a 1 (fração das palavras
da pergunta encontradas no título/tags, com peso menor no conteúdo). Se o melhor
artigo tiver score ≥ 0,5 (`ANSWER_THRESHOLD`, configurável no ConfigMap) o bot
responde; senão, oferece abrir um chamado com o histórico da conversa.

**E se o kb-service estiver fora do ar?**
O chatbot trata a falha (degradação suave): conta a métrica
`helpdesk_chat_upstream_errors_total` e oferece abrir chamado.

**Como funciona a triagem automática?**
`classify_priority()` procura palavras‑chave no assunto e descrição (sem
acentos): "fora do ar", "cobrança indevida" → urgente; "erro", "não funciona" →
alta; "dúvida", "sugestão" → baixa; senão média.

**Como garantem o round‑robin com várias réplicas?**
O contador é um `INCR` atômico no Redis, compartilhado por todas as réplicas.

**Uso de IA?**
O enunciado permite IA para o código‑fonte. A configuração de Docker e
Kubernetes foi estudada e é explicada pelo grupo (este guia).

"""Artigos iniciais do portal de autoatendimento.

São inseridos automaticamente na primeira inicialização (tabela vazia),
para que a demonstração já tenha conteúdo.
"""

SEED_ARTICLES = [
    {
        "title": "Como redefinir minha senha",
        "category": "Conta e acesso",
        "tags": "senha,login,acesso,esqueci,redefinir,recuperar",
        "content": (
            "Na tela de login clique em 'Esqueci minha senha', informe o e-mail da sua conta "
            "e abra o link que enviaremos em até 5 minutos. O link expira em 1 hora. "
            "Se o e-mail não chegar, verifique a caixa de spam."
        ),
    },
    {
        "title": "Como alterar ou fazer upgrade do meu plano",
        "category": "Planos e cobrança",
        "tags": "plano,upgrade,downgrade,mudar,assinatura,preco",
        "content": (
            "Acesse Configurações > Assinatura > Alterar plano. O upgrade é imediato e cobrado "
            "proporcionalmente aos dias restantes. O downgrade passa a valer no próximo ciclo."
        ),
    },
    {
        "title": "Como cancelar minha assinatura",
        "category": "Planos e cobrança",
        "tags": "cancelar,cancelamento,assinatura,encerrar,conta",
        "content": (
            "Em Configurações > Assinatura clique em 'Cancelar assinatura'. Você mantém o acesso "
            "até o fim do período já pago. Seus dados ficam disponíveis para exportação por 30 dias."
        ),
    },
    {
        "title": "Onde emitir a segunda via da nota fiscal",
        "category": "Planos e cobrança",
        "tags": "nota fiscal,nf,fatura,boleto,segunda via,recibo",
        "content": (
            "As notas fiscais ficam em Configurações > Faturas. Clique no ícone de download ao lado "
            "da fatura desejada. Notas são emitidas até 2 dias úteis após a confirmação do pagamento."
        ),
    },
    {
        "title": "Meu pagamento foi recusado, o que fazer?",
        "category": "Planos e cobrança",
        "tags": "pagamento,recusado,cartao,credito,cobranca,falha",
        "content": (
            "Confira se o cartão está válido e com limite. Você pode atualizar o cartão em "
            "Configurações > Pagamento e tentar novamente. Pagamentos por PIX são compensados na hora."
        ),
    },
    {
        "title": "Como convidar usuários para minha equipe",
        "category": "Equipe",
        "tags": "convidar,usuario,equipe,membro,time,permissao",
        "content": (
            "Vá em Equipe > Convidar, informe os e-mails e escolha o papel (Administrador, Agente "
            "ou Leitor). O convite vale por 7 dias. Administradores podem remover membros a qualquer momento."
        ),
    },
    {
        "title": "Como integrar com a nossa API",
        "category": "Integrações",
        "tags": "api,integracao,token,webhook,desenvolvedor,chave",
        "content": (
            "Gere um token em Configurações > API. Envie-o no cabeçalho Authorization: Bearer <token>. "
            "A documentação completa e exemplos de webhooks estão em /docs da API."
        ),
    },
    {
        "title": "Como exportar meus dados",
        "category": "Conta e acesso",
        "tags": "exportar,dados,backup,csv,download,lgpd",
        "content": (
            "Em Configurações > Privacidade clique em 'Exportar dados'. Você receberá um arquivo CSV "
            "por e-mail. Esse recurso atende aos requisitos da LGPD."
        ),
    },
    {
        "title": "O sistema está lento ou fora do ar",
        "category": "Problemas técnicos",
        "tags": "lento,lentidao,fora do ar,instabilidade,erro,status",
        "content": (
            "Consulte a página de status para ver incidentes em andamento. Limpe o cache do navegador "
            "e tente novamente. Se o problema continuar, abra um chamado informando o horário e prints do erro."
        ),
    },
]

# radar-family-office

No domínio Vercel, a página busca `/api/data`, que coleta as fontes sob demanda e usa cache de CDN por 10 minutos. Assim, a atualização não depende do cron do GitHub nem de commits de dados para disparar redeploys. `data/data.json` continua disponível como fallback local; o workflow do GitHub pode atualizá-lo em pushes de código ou por execução manual.

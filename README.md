# radar-family-office

No domínio Vercel, a página busca `/api/data`, que coleta as fontes sob demanda e usa cache de CDN por 10 minutos. A função mantém um cache de curta duração em memória e preserva a última seção válida quando uma fonte falha; `data/data.json` é o snapshot inicial de contingência. O endpoint `/api/health` informa a idade do snapshot e o estado das fontes. Assim, a atualização não depende do cron do GitHub nem de commits de dados para disparar redeploys. O workflow do GitHub pode atualizar o snapshot em pushes de código ou por execução manual.

As páginas [Política de Privacidade](privacidade.html) e [Termos de Uso e Aviso](termos.html) descrevem o armazenamento local de preferências, as fontes externas e o caráter informativo do conteúdo.

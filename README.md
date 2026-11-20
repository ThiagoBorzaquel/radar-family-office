# radar-family-office

O GitHub Actions coleta os dados a cada 20 minutos e atualiza `data/data.json` em `main`. O projeto Vercel conectado ao repositório redeploya automaticamente a cada commit. O cron usa minutos fora do início da hora para reduzir atrasos do agendador; o GitHub ainda pode atrasar ou descartar execuções agendadas.

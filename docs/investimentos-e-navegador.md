# Carteira e navegador do Axel

A atualização automática usa Playwright em modo oculto, com o perfil exclusivo
definido em `AXEL_WALLET_PLAYWRIGHT_USER_DATA_DIR`. Ela não abre janelas, não
controla abas existentes e não recorre ao perfil pessoal do Edge se a coleta falhar.

Com `AXEL_INVESTMENT_BACKGROUND_REFRESH_ENABLED=1`, a rotina roda enquanto o
Axel estiver aberto. Verifica a cada 10 minutos e tenta atualizar dados com mais
de 15 horas. Ao atualizar, invalida também o cache do briefing.

Se o acesso falhar, mantém os dados e a data anteriores, mostra um aviso na HUD
uma vez por sequência de falhas e continua tentando no intervalo normal.
O diagnóstico de saúde recebe a última tentativa e o último erro.

O briefing informa os proventos recebidos no mês corrente, capturados no gráfico
mensal autenticado da carteira. Totais acumulados e pagamentos previstos não
entram nesse valor. Sem uma leitura mensal disponível, o valor é omitido.
Para o desempenho da carteira, informa apenas percentuais, sem anunciar o
patrimônio ou o valor investido. Identifica o período ou a base da comparação.
A agenda usa os pagamentos da carteira para os próximos sete dias, mesmo em
finais de semana. Anuncia até dois por vez e só repete cada evento na véspera
e no dia do pagamento, uma vez em cada dia. O cache não repete avisos já falados.

Para entrar ou renovar o login no perfil exclusivo da carteira, execute:

```powershell
.\venv\Scripts\python.exe scripts/open_wallet_playwright_profile.py
```

Essa ação manual abre a janela do perfil da carteira. Faça login e feche a janela
antes da próxima sincronização. O perfil pessoal do Edge continua separado.

## Pesquisas na HUD

O botão **Pesquisar** na barra inferior abre o navegador interno, com endereço,
pesquisa no Google, voltar, avançar e recarregar. O painel pode ser fechado e
reaberto preservando a página. Links que abririam outra janela ficam no painel.

O navegador de pesquisa guarda sua própria sessão em
`%LOCALAPPDATA%/Axel/ResearchBrowserProfile`, separada da carteira e do Edge.
Entrar no Investidor10 nesse painel não renova o perfil da coleta automática.
Páginas externas não recebem a ponte de comandos da HUD.

Reinicie o Axel após instalar as alterações para carregar a HUD e a rotina novas.

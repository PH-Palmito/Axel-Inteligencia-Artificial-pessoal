# Backlog de completude do Axel

Este é o critério de evolução do produto: ser um assistente local rápido, completo, confiável e claro sobre os próprios limites. A ordem abaixo privilegia o que evita respostas erradas, elimina espera desnecessária e torna uma função realmente utilizável.

## P0 — Confiabilidade e resposta imediata

- Garantir contrato de frescor para toda informação externa: cada resposta de carteira, clima, agenda, navegador e notícia deve carregar data, fonte e validade; dado vencido não pode ser apresentado como atual.
- Corrigir a extração de métricas da carteira para rejeitar textos como `Rentabilidade Análise`, preservar o valor bruto e informar campo ausente em vez de inventar um indicador.
- Generalizar a entrega de resultados de background: toda tarefa deve aparecer no histórico da conversa, manter resultado persistido consultável e poder ser repetida sem depender de IA remota.
- Criar respostas locais de recuperação para perguntas comuns quando o provedor remoto falhar; o Axel deve continuar útil e explicar a limitação sem encerrar a conversa.
- Registrar e expor falhas de TTS, STT, navegador, integração e tarefas de background com causa, última tentativa e ação de recuperação.
- Validar o início automático em reboot real e eliminar o aborto `forrtl error (200)` visto ao fechar a janela/encerrar o processo de voz.
- Medir e estabelecer metas de latência ponta a ponta para hotword, transcrição, rota, action, modelo e fala; usar cache e execução em segundo plano quando a meta não for atendida.

## P1 — Assistência diária completa

- Fazer o refresco da carteira funcionar de modo agendado, configurável e observável; hoje ele pode ficar desativado e deixar o briefing com um snapshot antigo.
- Transformar agenda ICS em integração de calendário de verdade, com sincronização bidirecional, conflitos e status de conexão.
- Implementar pesquisa atual com fontes e citações para perguntas abertas, mantendo resposta local rápida para pedidos simples.
- Consolidar memória curta, episódica, longa, preferências e contexto de projeto em um índice com prioridade, escopo, validade e explicação de influência.
- Permitir que o Axel explique “por que se adaptou assim” e reverta regras em linguagem natural em todos os domínios.
- Completar os contextos por domínio: estudo, código, treino, rotina e investimentos, incluindo mudanças temporárias que expiram sozinhas.
- Tornar briefing adaptável por horário, dia, assunto e contexto, incluindo escolha explícita de seções e frequência.
- Evoluir o acompanhamento de treino: registro de frequência, leitura de ficha e ativação de plano após confirmação.

## P2 — Automação e canais com qualidade de produto

- Substituir integrações simuladas por provedores reais, começando pelos LEDs de teclado, e mostrar claramente quando um recurso estiver em simulação.
- Ampliar o command deck para ações com argumentos, confirmações, histórico e repetição segura.
- Documentar todos os comandos importantes com entrada, resultado, risco, confirmação e recuperação.
- Empacotar instalador Windows, atualização e diagnóstico pós-instalação após estabilizar os comandos críticos.
- Completar a política remota para Telegram e outros canais: allowlist, confirmação, limites de ação, resultados e recuperação de falhas.

## Configurações que reduzem capacidade hoje

- A escuta por hotword, personalidade e proatividade podem estar desligadas por preferência; o painel deve deixar isso explícito e permitir ativação simples.
- Avisos de conclusão de tarefas agora estão ativados, mas continuam respeitando modo foco/silencioso e preferências adaptativas.
- Integrações dependem de credenciais e serviços locais disponíveis; o diagnóstico deve apontar exatamente o que falta e oferecer o próximo comando seguro.

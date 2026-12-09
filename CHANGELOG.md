## Correção de luminosidade

- Lanterna preserva a luminosidade original do efeito fora do cursor e adiciona iluminação local, sem escurecer o fundo.

# Correção dos seletores GTK

- Menus de opções substituídos por listas em janelas com rolagem; fonte personalizada preservada.

# Registro de alterações

## Consolidação Standalone

- Retorno ao motor OpenGL direto; plugin KDE Native experimental excluído do pacote.
- Lock exclusivo do motor, detecção de processos externos e janela única GTK Application.
- GUI com prévia ilustrativa animada, cartões de paletas, sliders e 12 paletas.
- Revisões do Topographic e da interação Fluid; preservados Trail e Lantern.
- Documentação e instaladores reunidos.
- Limitação conhecida: ícones do Plasma podem ficar atrás do wallpaper.
- Nesta consolidação: validação estática e integridade do ZIP; nenhum novo teste gráfico.

## Revisão 1.2

- Novos fundos GPU nativos: `topographic` (contornos de relevo com Bayer 8×8/64 níveis), `ribbon` (dobras líquidas com contornos gravados) e `zine` (meio-tom a 45° com moiré orbital).
- Nova opção `--bpm` (0–300) para sincronização rítmica manual nos três fundos; `--set bpm=N` pode ser aplicado ao vivo. Não captura áudio do sistema.
- Manual, README e catálogo `--list` atualizados.
- Testes: compilação Python, catálogo/validação CLI, configuração ao vivo, compilação GLSL de todos os 19 presets e render headless dos três presets novos em contexto EGL/OpenGL sem erros.
- Os três fundos são implementações próprias no shader OpenGL do asciiwall, inspiradas nas descrições da galeria pública; não são uma cópia exata dos shaders do site.

## Revisão 1.1

- Diagnóstico `--doctor` para verificar Python, PyGObject, Cairo, NumPy, GTK3, Layer Shell e bibliotecas OpenGL.
- Mensagem de dependência NumPy com comando de instalação para DNF, Pacman ou APT.
- Detecção do backend GDK para diferenciar Wayland e X11 nos avisos.
- No Wayland genérico, `--pointer auto` não usa eventos locais automaticamente quando não existe uma fonte global conhecida; isso evita capturar cliques do desktop inadvertidamente.
- `--pointer events` continua disponível como escolha explícita, com aviso sobre possível captura de cliques.
- Aviso explícito sobre a falta de suporte a `wlr-layer-shell` no GNOME/Mutter Wayland e sobre a natureza limitada do fallback.
- Limpeza de shaders, programas, texturas, FBO e VAO em inicializações OpenGL incompletas e antes de recriar o renderer.
- Validação antecipada de limites numéricos importantes.
- Validação completa de valores do `--set` antes de gravá-los; opções de inicialização que exigem reinício são rejeitadas como alterações ao vivo.
- Opções inversas para booleanos (`--no-gl-es`, `--patch`, `--no-stats`, `--no-invert`, `--layer`).
- Atualização das métricas de fonte quando a configuração CPU altera `font` ou `font-size` ao vivo.
- Novo preset GPU `aurora`, com cortinas boreais animadas.
- Proteção numérica contra singularidades no shader `caustics`.
- Instaladores de dependências para Fedora e Arch, README e manual completo em português.

## Limitações de validação desta entrega

O código passou por compilação Python, testes da interface CLI, validação de argumentos, gravação/validação da configuração ao vivo e testes de geração dos efeitos CPU que não dependem de GdkPixbuf. O ambiente de validação não possui PyGObject/GTK3, portanto não foi possível abrir uma janela real, verificar o posicionamento no desktop ou compilar/executar os shaders na GPU. Esses testes finais precisam ser feitos na sessão gráfica Fedora/Arch do usuário.


### Seletor de fontes
A GUI lista fontes monoespaçadas instaladas, prioriza famílias recomendadas e permite digitar uma fonte personalizada. A prévia ilustrativa usa a fonte escolhida via Pango. Fontes não são instaladas automaticamente.

## Interface intuitiva

A GUI apresenta abas Visual, Detalhes, Mouse, Avançado e Sistema, nomes em português, explicações junto aos controles, fontes instaladas, cartões de paletas e prévia ilustrativa. Opções com * exigem reiniciar. Restaurar padrões pede confirmação. O motor Standalone não foi alterado.

## Aba Desempenho

Mostra FPS desenhados por monitor, tempo de desenho na CPU, renderizador, monitores com amostras, CPU e RAM do motor. Atualiza a cada segundo, independentemente da opção de diagnóstico no terminal. FPS não mede apresentação pelo compositor; tempo OpenGL não mede execução real na GPU. Reinicie o motor após atualizar.

## Atualização: monitores e interação
- Sistema → Disposição das telas: Independentes, Estendidas (GPU) ou Somente principal. Clique em Iniciar/reiniciar. Estendido usa coordenadas globais e relógio comum, sem framebuffer gigante. Field mantém campos independentes; CPU usa modo independente se solicitado estendido. Mudanças físicas de monitores exigem reiniciar. Escalas diferentes podem causar descontinuidades na grade de caracteres.
- Mouse: Lanterna ou Desligado. Rastro, Fluido e Automático em revisão; configurações antigas migram para Lanterna. Efeitos CPU não têm interação nesta versão. A captura Events no KDE pode interferir nos cliques.
- Otimizações: buffer de cursor reutilizado, textura de palavra mínima fora de Field, sem histórico de rastro para Lanterna, sem reconstrução de recursos GL para mudanças simples de cor e velocidade; prévia suspensa quando a GUI não está ativa. Não há redução de RAM ou FPS comprovada em hardware real.
- Validação: sintaxe e argumentos Python; teste gráfico no KDE pendente.


### Identificação do renderizador dos efeitos

O seletor identifica GPU e CPU usando as categorias do motor. Contour aceita ambos, mas Automático usa CPU; selecione GPU — OpenGL em Sistema para usar a versão GPU. Efeitos CPU podem apresentar menor fluidez.

## English interface
- Translated Control Center labels, hints, dialogs and status messages to English. Engine unchanged.

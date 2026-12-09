# Asciiwall Standalone
Wallpaper ASCII animado para Linux, com GTK3/Cairo e OpenGL direto. Inclui 19 presets GPU, efeitos CPU, 12 paletas, interação com mouse e Control Center com prévias ilustrativas.

## Instalação
Extraia todos os arquivos em uma pasta permanente, por exemplo `~/Documents/AsciiWall`.
- Fedora: `bash install-fedora.sh`
- Arch: `bash install-arch.sh`
- Diagnóstico: `python3 asciiwall.py --doctor`
- GUI: `python3 asciiwall-gui.py`
- Motor: `python3 asciiwall.py --effect ribbon --pointer events`

Se as dependências já estiverem instaladas, não repita o instalador. A GUI não precisa de sudo. Feche as instâncias antigas antes de atualizar. Preserve `~/.config/asciiwall/`.

Veja MANUAL_ASCIIWALL.md para configuração, menu de aplicativos e autostart; COMPATIBILITY.md para ambientes; TROUBLESHOOTING.md para erros; CHANGELOG.md para histórico e CREDITS.md para origem.

O Standalone pode cobrir ícones do KDE. A prévia da GUI não reproduz exatamente os shaders. O plugin nativo experimental não faz parte deste pacote.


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

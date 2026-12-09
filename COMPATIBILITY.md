# Compatibilidade

| Ambiente | Situação |
|---|---|
| Fedora KDE Plasma Wayland | Funcionamento Standalone observado pelo usuário; ícones podem ficar cobertos |
| Arch Linux | Instalador de dependências disponível; sessão gráfica não validada |
| CachyOS, EndeavourOS, Manjaro | Candidatos ao instalador Arch; não testados |
| Nobara | Candidato ao instalador Fedora; não testado |
| Ubuntu, Debian, Mint, openSUSE | Dependências manuais; não testados |
| GNOME Wayland | Mutter não suporta wlr-layer-shell; fallback não garante wallpaper |
| Hyprland, Sway | Layer Shell disponível; integração não testada |
| COSMIC, Cinnamon Wayland | Não testados |
| KDE, GNOME, XFCE, Cinnamon, MATE em X11 | Backend DESKTOP previsto; não testado |
| Pantheon | Não testado |

Requisitos: Python 3, GTK3, PyGObject, Cairo, NumPy, GTK Layer Shell para compositores compatíveis e OpenGL 3.3 ou GLES 3.0 para GPU. O desempenho depende do driver, resolução e configurações. `events` pode interceptar cliques; `auto` pode desativar o mouse; `none` desativa a captura. A GUI pode funcionar mesmo quando o compositor não permite wallpaper real.

## Atualização: monitores e interação
- Sistema → Disposição das telas: Independentes, Estendidas (GPU) ou Somente principal. Clique em Iniciar/reiniciar. Estendido usa coordenadas globais e relógio comum, sem framebuffer gigante. Field mantém campos independentes; CPU usa modo independente se solicitado estendido. Mudanças físicas de monitores exigem reiniciar. Escalas diferentes podem causar descontinuidades na grade de caracteres.
- Mouse: Lanterna ou Desligado. Rastro, Fluido e Automático em revisão; configurações antigas migram para Lanterna. Efeitos CPU não têm interação nesta versão. A captura Events no KDE pode interferir nos cliques.
- Otimizações: buffer de cursor reutilizado, textura de palavra mínima fora de Field, sem histórico de rastro para Lanterna, sem reconstrução de recursos GL para mudanças simples de cor e velocidade; prévia suspensa quando a GUI não está ativa. Não há redução de RAM ou FPS comprovada em hardware real.
- Validação: sintaxe e argumentos Python; teste gráfico no KDE pendente.

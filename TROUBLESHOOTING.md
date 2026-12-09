# Solução de problemas

- Permissão negada: use `python3 asciiwall.py` ou `chmod +x asciiwall.py`.
- Arquivo não encontrado: confira `ls ~/Documents/AsciiWall` e a capitalização.
- Dependências: `python3 asciiwall.py --doctor`.
- Opções disponíveis: `python3 asciiwall.py --list`.
- Mouse no KDE Wayland: selecione `events` e reinicie; pode interceptar cliques. `none` desativa a captura.
- Ícones cobertos: limitação conhecida do Standalone, não resolvida pela captura do mouse.
- FPS baixo: confira FPS, renderer, resolução e tamanho da fonte; desative o plugin KDE Native experimental se ainda estiver selecionado.
- CPU/GPU ou captura do mouse: mudanças exigem reinício.
- Instâncias antigas: feche a GUI e execute `pkill -f '[a]sciiwall-native.py'` e `pkill -f '[a]sciiwall.py'` antes de atualizar. A versão atual tem proteção contra duplicatas.
- Autostart: confira `~/.config/autostart/asciiwall.desktop` e o caminho do motor. Veja o manual.

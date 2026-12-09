# asciiwall — Manual do usuário

Versão desta revisão: Standalone com prévias, 12 paletas e proteção contra múltiplas instâncias

O **asciiwall** desenha fundos animados com caracteres, símbolos ou pontos. Ele usa GTK3 para criar a janela, Cairo no modo CPU e OpenGL no modo GPU. Não usa navegador.

> **Nota importante sobre GNOME Wayland:** o GNOME/Mutter não implementa o protocolo `wlr-layer-shell`, necessário para colocar uma janela GTK na camada real de wallpaper. Instalar `gtk-layer-shell` não altera essa limitação do compositor. No GNOME Wayland, o programa pode iniciar como janela de fallback, mas não há garantia de que fique atrás dos ícones nem de que funcione como papel de parede real. Em X11 e em compositores Wayland compatíveis com Layer Shell, o comportamento depende do suporte do ambiente. Consulte a seção [Compatibilidade](#compatibilidade-e-limitações).

## 1. Instalação

### Fedora 43 ou posterior

```bash
sudo dnf install -y python3 python3-gobject gtk3 python3-cairo python3-numpy gtk-layer-shell mesa-libGL mesa-libEGL
```

### Arch Linux

```bash
sudo pacman -S --needed python gtk3 python-gobject python-cairo python-numpy gtk-layer-shell mesa libglvnd
```

Os pacotes `gtk-layer-shell` são necessários somente para ambientes Wayland que implementem Layer Shell; o programa ainda pode ser executado sem esse protocolo, mas o resultado da janela de fundo dependerá do desktop.

### Preparar e iniciar

Na pasta onde está o arquivo:

```bash
chmod +x asciiwall.py
./asciiwall.py --doctor
./asciiwall.py --list
./asciiwall.py
```

`--doctor` mostra se Python, PyGObject, Cairo, NumPy, GTK3 e bibliotecas OpenGL estão disponíveis. A detecção de bibliotecas OpenGL não garante que a GPU consiga criar um contexto OpenGL 3.3; isso só é confirmado ao iniciar um efeito GPU.

Não é recomendado instalar PyGObject/GTK do PyPI em um ambiente virtual comum. Use os pacotes da distribuição para manter os módulos Python e as bibliotecas GTK do sistema compatíveis.

## 2. Como escolher o fundo e o renderizador

O renderizador pode ser `auto`, `gl` ou `cpu`:

- `auto` (padrão): usa GPU para os fundos OpenGL e CPU para os fundos clássicos. `contour` usa CPU por padrão.
- `gl`: força OpenGL. Use com qualquer fundo de `PRESETS`, inclusive `contour`.
- `cpu`: força Cairo/CPU. Só aceita `contour`, `rain`, `wave`, `stars` e `image`.

Exemplos:

```bash
./asciiwall.py --effect caustics                   # GPU automática
./asciiwall.py --renderer gl --effect contour      # contour na GPU
./asciiwall.py --renderer cpu --effect contour     # contour na CPU
./asciiwall.py --renderer cpu --effect rain        # chuva na CPU
./asciiwall.py --renderer cpu --effect image --image ~/Imagens/foto.jpg
```

### Fundos OpenGL (GPU)

| Nome (`--effect`) | Aparência |
|---|---|
| `fluid` | Campo fluido, com redemoinhos e deformação suave. |
| `swell` | Ondas largas e ondulação orgânica. |
| `drift` | Nuvens/correntes de ruído que derivam lentamente. |
| `halo` | Anel luminoso orgânico que pulsa e muda de forma. |
| `caustics` | Padrões de luz refratada, lembrando reflexos na água. |
| `contour` | Relevo topográfico com curvas de nível. |
| `ripple` | Ondas circulares que se expandem como gotas na água. |
| `mesh` | Campos luminosos que se movem e se sobrepõem. |
| `interference` | Anéis de interferência que se cruzam. |
| `constellation` | Pontos luminosos ligados por linhas, como constelações. |
| `cascade` | Colunas/cascatas de caracteres em movimento. |
| `estuary` | Campo fluido ramificado, deformado pela interação do cursor. |
| `capillary` | Rede orgânica de veios com pulsos luminosos. |
| `shockwave` | Correntes alongadas com frentes circulares de choque. |
| `aurora` | Cortinas boreais ondulantes, com dobras e faixas luminosas. |
| `topographic` | Mapa de relevo com curvas de nível, 64 níveis de intensidade e retícula Bayer 8×8. |
| `ribbon` | Dobras líquidas em faixas, com contornos finos que lembram uma gravura ASCII. |
| `zine` | Meio-tom editorial inclinado a 45°, com padrões moiré e órbitas concêntricas. |
| `field` | Campo de caracteres que revela uma palavra grande no fundo. |

Exemplos:

```bash
./asciiwall.py --effect fluid --palette ocean
./asciiwall.py --effect halo --palette ember --glow 1.2
./asciiwall.py --effect field --word FEDORA --palette forest
./asciiwall.py --effect ripple --cursor own
./asciiwall.py --effect topographic --palette graphite
./asciiwall.py --effect ribbon --palette ocean --speed 0.8
./asciiwall.py --effect zine --palette paper --bpm 110
```

Os três fundos novos são implementações nativas para o shader OpenGL do asciiwall, inspiradas nas descrições públicas da galeria Asciify. Não são uma cópia pixel a pixel dos shaders proprietários/deployados no site. A galeria menciona áudio/BPM opcional; nesta versão do asciiwall, `--bpm` oferece sincronização manual por batidas. **Não há captura/análise automática do áudio do PipeWire/PulseAudio.** Para desligar o pulso, use `--bpm 0`.

Também é possível ajustar o BPM sem reiniciar:

```bash
./asciiwall.py --set bpm=120
```

### Fundos Cairo (CPU)

| Nome | Aparência |
|---|---|
| `contour` | Terreno topográfico animado, com faixas ou linhas. O cursor pode levantar o relevo. |
| `rain` | Chuva de caracteres em colunas, com cabeças claras e rastros esmaecidos. |
| `wave` | Campo de ondas senoidais em caracteres. |
| `stars` | Estrelas que atravessam o fundo e cintilam. |
| `image` | Converte uma imagem em caracteres, usando luminância e, opcionalmente, as cores originais. |

O efeito `image` exige `--image caminho/arquivo`. A imagem é recortada para preencher a tela (cover). Exemplo:

```bash
./asciiwall.py --renderer cpu --effect image --image ~/Imagens/paisagem.jpg --color-mode full --shimmer 0
```

`--color-mode full` preserva as cores da imagem. `accent` (padrão) usa a cor principal escolhida. `--invert` inverte a luminância. `--shimmer 0` torna a imagem estática e reduz o trabalho de atualização.

## 3. Paletas de cores

`--palette` aceita:

| Paleta | Cor/estilo geral |
|---|---|
| `violet` | Violeta com destaque lilás. (padrão) |
| `graphite` | Cinza/grafite. |
| `ember` | Laranja e tons de brasa. |
| `forest` | Verde. |
| `ocean` | Azul/ciano. |
| `rose` | Rosa. |
| `amber` | Amarelo/âmbar. |
| `mono` | Monocromático branco/preto. |
| `paper` | Texto escuro sobre fundo claro. |
| `crimson` | Vermelho intenso. |
| `mint` | Verde turquesa. |
| `lavender` | Lilás pastel. |

As cores individuais substituem as cores da paleta:

- `--color '#RRGGBB'`: cor principal.
- `--accent '#RRGGBB'`: cor de destaque. No contour, destaca as linhas mestras.
- `--bg '#RRGGBB'`: cor de fundo.
- `--trail-color '#RRGGBB'`: cor do rastro do cursor.

Aceita hexadecimal com seis dígitos (`#aabbcc`) ou três (`#abc`). Coloque a cor entre aspas para evitar problemas com o shell.

Exemplo:

```bash
./asciiwall.py --effect contour --palette graphite --color '#80c8ff' --accent '#ffffff' --bg '#050910'
```

## 4. Conjuntos de caracteres

`--charset` aceita o nome de um conjunto pronto ou uma sequência de caracteres digitada diretamente. A sequência deve ir do caractere mais vazio ao mais denso; o primeiro espaço é acrescentado automaticamente quando necessário.

| Nome | Caracteres/estilo |
|---|---|
| `standard` | ` .:-=+*#%@` — escala ASCII padrão. |
| `asciify` | ` .:-=+YCIFSA#@` — letras e símbolos em escala curta. |
| `minimal` | ` .:+` — poucos níveis, visual limpo. |
| `detailed` | ` .,:;-~=+*xX#%@` — mais gradações. |
| `letters` | Letras maiúsculas/minúsculas em escala. |
| `technical` | Pontuação e símbolos técnicos. |
| `dense` | Escala de caracteres longa e densa. |
| `geometry` | Símbolos geométricos e blocos. |
| `blocks` | Blocos de sombreamento `░▒▓█`. |
| `bullets` | Pontos de tamanhos diferentes. |
| `binary` | `0` e `1`. |
| `code` | Pontuação de código. |
| `fish` | Símbolos que lembram formas de peixe. |
| `kanji` | Caracteres CJK. Requer fonte com esses glifos. |
| `matrix` | Katakana e números estilo terminal. |
| `katakana` | Katakana. Requer fonte compatível. |
| `stars` | Estrelas/símbolos luminosos. |
| `circuit` | Traços e cruzamentos de circuito. |
| `math` | Símbolos matemáticos. |
| `bars` | Barras de altura variável. |
| `quadrants` | Blocos em quadrantes. |
| `numbers` | Dígitos em escala. |
| `terminal` | Pontos e círculos. |
| `braille` | Padrões Braille. Requer fonte compatível. |
| `levels70` | Escala longa inspirada na escala de 70 níveis de Dustin W. Bourke. |

Exemplos:

```bash
./asciiwall.py --effect wave --charset blocks
./asciiwall.py --effect caustics --charset braille
./asciiwall.py --effect rain --rain-chars '01アイウエオ'
./asciiwall.py --effect contour --charset ' .,:;ox%#@'
```

No efeito `rain`, `--rain-chars` define separadamente os caracteres das gotas. Nos outros fundos, `--charset` controla a escala. No renderizador GPU, `--texture letters` troca a escala por letras distribuídas pelo campo.

## 5. Cursor e interação

### Modos de cursor (GPU)

`--cursor` aceita:

- `auto` (padrão): escolhe a resposta própria do fundo quando existe; caso contrário usa a resposta padrão associada ao efeito.
- `trail`: o cursor deixa um rastro luminoso.
- `fluid`: o cursor empurra/deforma o campo.
- `lantern`: ilumina a região ao redor do cursor.
- `off`: desliga a resposta ao cursor.
- Os fundos `ripple`, `estuary`, `capillary` e `shockwave` têm reação própria selecionável por `auto`.

No caminho CPU, o rastro de caracteres é controlado por `--trail`/`--no-trail`.

### Fonte da posição do mouse

`--pointer` aceita:

- `auto` (padrão): tenta um provedor global conhecido; em Wayland genérico, se não houver provedor global, desativa o rastro para não capturar cliques do desktop.
- `hyprland`: usa o socket IPC do Hyprland. Encerra com erro se o socket não for encontrado.
- `x11`: lê a posição global no X11.
- `events`: usa eventos locais sobre a janela. Pode fazer a janela capturar cliques enquanto o ponteiro está sobre ela; use apenas conscientemente.
- `none`: não consulta o cursor.

`--no-trail` desliga o rastro no CPU. `--cursor off` desliga a resposta ao cursor no GPU. `--trail-radius` controla o raio em pixels e `--trail-fade` a duração do desaparecimento em segundos. `--trail-color` muda a cor no modo CPU.

## 6. Opções de aparência e movimento

| Opção | Padrão | O que faz |
|---|---:|---|
| `--speed` | `1.0` | Multiplicador da velocidade da animação. Valores menores deixam o movimento mais lento. |
| `--bpm` | `0` | Pulso rítmico manual para `topographic`, `ribbon` e `zine`. Use 1–300; `0` desliga. Não captura nem analisa áudio do sistema. |
| `--density` | `0.55` | Densidade de chuva/estrelas; efeito depende do fundo. |
| `--font` | `monospace` | Família tipográfica. |
| `--font-size` | `13` | Tamanho da célula/caractere. Maior = menos células e menor custo; menor = mais detalhe e maior custo. |
| `--fps` | `60` | Limite de atualização da janela/cursor. |
| `--sim-fps` | automático | Limite de atualização do fundo CPU; os padrões são 20 para contour/wave/image e 30 para rain/stars. |
| `--opacity` | `1.0` | Opacidade da tinta no GPU, de 0 a 1. |
| `--glow` | `1.0` | Intensidade do brilho. Em contour CPU, `0` desliga a camada de glow. |
| `--quiet` | `0.0` | Deixa o centro do campo GPU mais vazio, de 0 a 1. |
| `--mark` | `glyph` | GPU: `glyph` usa caracteres; `dot` usa pontos de meio-tom. |
| `--texture` | `ramp` | GPU: `ramp` usa a escala de caracteres; `letters` espalha letras iluminadas. |
| `--word` | `ASCII` | Palavra usada pelo fundo GPU `field`. |
| `--aa` | `gray` | CPU: `gray` suaviza as bordas; `none` deixa o desenho mais pixelado e pode reduzir o custo de renderização. |

### Opções específicas de `contour`

| Opção | Padrão | O que faz |
|---|---:|---|
| `--style` | `bands` | `bands` desenha faixas graduadas com glow; `lines` desenha linhas finas. |
| `--spacing` | `11` | Distância média entre curvas, em células. |
| `--line-width` | `1.6` | Meia-largura das faixas, em células. |
| `--min-level` | `2` | Menor nível de caracteres incluído; `1` inclui também o ponto mais fraco e pode custar mais. |
| `--glow-radius` | `2` | Alcance do glow em células. Precisa ser pelo menos 1. |
| `--scale` | `1` | Escala das formas do terreno; valores maiores criam formas maiores. |
| `--warp` | `2.5` | Intensidade dos anéis que o cursor levanta; `0` desliga essa deformação. |
| `--seed` | `7` | Semente do terreno; a mesma semente reproduz a mesma estrutura inicial. |
| `--no-patch` | desligado | Desativa a atualização por diferença no contour CPU. Use se notar artefatos ou falhas visuais. |

### Opções específicas de `image`

| Opção | Padrão | O que faz |
|---|---:|---|
| `--image` | — | Caminho obrigatório da imagem. |
| `--color-mode` | `accent` | `accent` usa uma cor; `full` conserva as cores da imagem. |
| `--shimmer` | `0.12` | Intensidade do brilho ondulante; `0` torna a imagem estática. |
| `--invert` | desligado | Inverte a luminância da imagem. |

## 7. Desempenho: como ajustar

O principal controle de custo é o número de células desenhadas. Em geral, `--font-size` maior produz uma grade menor e reduz o trabalho; `--font-size` menor revela mais detalhes, mas exige mais CPU/GPU.

### Perfil leve (CPU)

```bash
./asciiwall.py --renderer cpu --effect contour --font-size 15 --sim-fps 12 --fps 30 --aa none --glow 0.5 --no-trail --min-level 3
```

### Perfil equilibrado (GPU)

```bash
./asciiwall.py --renderer gl --effect fluid --font-size 15 --fps 45 --cursor off --glow 0.6
```

### Perfil de maior detalhe (GPU)

```bash
./asciiwall.py --renderer gl --effect caustics --font-size 11 --fps 60 --cursor trail --glow 1.0
```

Esses comandos são pontos de partida, não benchmarks. Consumo e fluidez dependem da resolução, da GPU, do compositor, da fonte e do efeito escolhido.

### Medir antes de ajustar

```bash
./asciiwall.py --stats --effect contour
./asciiwall.py --stats --renderer gl --effect fluid
```

As estatísticas são impressas no terminal a cada três segundos. No CPU, mostram tempos de desenho, simulação, efeito, glifos, atualização por diferença e glow. No GPU, mostram FPS, tempo de CPU por quadro e tamanho da grade.

## 8. Alterar opções sem reiniciar (`--set`)

Com o asciiwall em execução, abra outro terminal e use `--set`:

```bash
./asciiwall.py --set effect=caustics palette=ocean charset=matrix
./asciiwall.py --set speed=0.6 glow=0.4 opacity=0.85
./asciiwall.py --set cursor=lantern trail=off
```

A configuração é gravada em:

```text
~/.config/asciiwall/live.conf
```

ou em `$XDG_CONFIG_HOME/asciiwall/live.conf`, caso essa variável esteja definida. O programa em execução verifica alterações aproximadamente a cada meio segundo.

Para ver o que está salvo:

```bash
./asciiwall.py --set
```

Para apagar as opções salvas:

```bash
./asciiwall.py --set reset
```

As opções salvas são aplicadas depois dos argumentos da linha de comando; portanto, enquanto houver uma opção conflitante em `live.conf`, ela prevalece sobre o valor da linha de comando ao iniciar. Use `--set reset` para voltar ao comportamento definido somente pelo comando.

A troca CPU↔GPU exige reiniciar. Também exigem reinicialização: `renderer`, `no-layer`, `monitor`, `pointer`, `gl-es`, `fps`, `sim-fps`, `stats`, `aa`, `no-patch`, além de listar/diagnosticar e da própria ação `set`. Opções de janela/compositor não são reaplicadas durante a execução.

Exemplos de booleanos ao vivo:

```bash
./asciiwall.py --set invert=on
./asciiwall.py --set invert=off
./asciiwall.py --set trail=off
./asciiwall.py --set trail=on
```

## 9. Opções de inicialização e diagnóstico — referência completa

| Opção | Padrão | Descrição |
|---|---|---|
| `-h`, `--help` | — | Mostra a ajuda e todas as opções disponíveis. |
| `--effect NOME` | `contour` | Seleciona um fundo da lista GPU ou CPU. |
| `--renderer auto\|gl\|cpu` | `auto` | Seleciona o caminho gráfico. |
| `--palette NOME` | `violet` | Seleciona uma das doze paletas. |
| `--cursor auto\|trail\|fluid\|lantern\|off` | `auto` | Seleciona a resposta do cursor no GPU. |
| `--mark glyph\|dot` | `glyph` | GPU: caracteres ou pontos. |
| `--texture ramp\|letters` | `ramp` | GPU: escala de caracteres ou letras. |
| `--opacity VALOR` | `1.0` | GPU: opacidade de 0 a 1. |
| `--quiet VALOR` | `0.0` | GPU: centro mais vazio, 0 a 1. |
| `--word TEXTO` | `ASCII` | Texto para o preset `field`. |
| `--gl-es` / `--no-gl-es` | desligado | Solicita OpenGL ES 3.0 em vez de OpenGL 3.3. |
| `--list` | — | Lista fundos, caracteres e paletas e encerra. |
| `--doctor` | — | Diagnostica dependências, backend e bibliotecas. |
| `--set [CHAVE=VALOR ...]` | — | Salva opções ao vivo; sem pares mostra o arquivo; `reset` limpa. |
| `--image CAMINHO` | — | Imagem de origem para `image`. |
| `--color HEX` | paleta | Cor principal. |
| `--accent HEX` | paleta/cor derivada | Cor de destaque. |
| `--bg HEX` | paleta | Cor de fundo. |
| `--color-mode accent\|full` | `accent` | Imagem: cor escolhida ou cores originais. |
| `--charset NOME\|TEXTO` | `standard` | Conjunto ou sequência de caracteres. |
| `--rain-chars TEXTO` | sequência interna | Caracteres usados em `rain`. |
| `--font FAMÍLIA` | `monospace` | Família tipográfica. |
| `--font-size PX` | `13` | Tamanho da fonte/célula. |
| `--fps N` | `60` | Limite de atualização da janela. |
| `--sim-fps N` | por efeito | Limite de simulação CPU. |
| `--no-patch` / `--patch` | patch ligado | Desliga/reativa atualização por diferença no contour CPU. |
| `--aa gray\|none` | `gray` | Antialiasing CPU. |
| `--stats` / `--no-stats` | desligado | Liga/desliga estatísticas no terminal. |
| `--speed N` | `1.0` | Velocidade da animação. |
| `--bpm N` | `0` | Pulso rítmico manual em `topographic`, `ribbon` e `zine` (0–300; não é captura de áudio). |
| `--density N` | `0.55` | Densidade de chuva/estrelas. |
| `--seed N` | `7` | Semente do terreno contour. |
| `--style bands\|lines` | `bands` | Estilo do contour CPU. |
| `--spacing N` | `11` | Espaçamento de curvas do contour. |
| `--line-width N` | `1.6` | Largura das faixas contour. |
| `--glow N` | `1.0` | Intensidade do brilho. |
| `--min-level N` | `2` | Nível mínimo de densidade no contour. |
| `--glow-radius N` | `2` | Raio do glow contour. |
| `--scale N` | `1.0` | Escala do terreno contour. |
| `--warp N` | `2.5` | Deformação pelo cursor no contour. |
| `--shimmer N` | `0.12` | Brilho ondulante da imagem. |
| `--invert` / `--no-invert` | desligado | Inverte/não inverte luminância da imagem. |
| `--trail` / `--no-trail` | ligado | Liga/desliga rastro no CPU. |
| `--trail-color HEX` | cor derivada | Cor do rastro CPU. |
| `--trail-radius PX` | `95` | Raio de influência do cursor. |
| `--trail-fade SEG` | `0.4` | Duração de desaparecimento do rastro. |
| `--pointer MODO` | `auto` | Fonte de posição do mouse. |
| `--no-layer` / `--layer` | layer permitido | Desativa/permite tentar GTK Layer Shell. |
| `--monitor N` | todos | Usa somente o monitor com índice N. |

## 10. Compatibilidade e limitações

- **Fedora e Arch:** os pacotes de dependências listados neste manual fornecem GTK3, PyGObject, Cairo, NumPy, GTK Layer Shell e bibliotecas OpenGL. `./asciiwall.py --doctor` ajuda a identificar componentes ausentes.
- **GNOME Wayland:** o Layer Shell não é suportado pelo Mutter. O programa avisa e usa uma janela GTK de fallback, que pode não se comportar como papel de parede. Não há uma opção de linha de comando que torne o Mutter compatível com esse protocolo.
- **X11:** o caminho de janela `DESKTOP` é usado quando Layer Shell não está disponível; a posição global do mouse pode ser lida pelo backend X11.
- **Wayland com Layer Shell:** o posicionamento como wallpaper funciona apenas quando o compositor implementa o protocolo. O modo automático evita usar eventos locais de mouse em Wayland genérico se não houver fonte global, para preservar os cliques do desktop.
- **Cursor em Wayland genérico:** `--pointer events` habilita o rastro local, mas pode capturar cliques quando o cursor está sobre a janela. `auto` prioriza segurança e pode deixar o rastro desligado.
- **OpenGL:** o renderer GPU precisa criar um contexto OpenGL 3.3 (ou OpenGL ES 3.0 com `--gl-es`). A disponibilidade de `libGL`/`libEGL` sozinha não garante suporte de driver/contexto.
- **Fontes:** conjuntos como `kanji`, `katakana`, `matrix` e `braille` dependem de uma fonte que contenha os glifos. Caso apareçam quadrados ou espaços, escolha outra fonte com `--font`.

## 11. Solução de problemas

1. Rode `./asciiwall.py --doctor` e confira as dependências.
2. Rode `./asciiwall.py --list` para conferir os nomes válidos.
3. Se um fundo GPU não iniciar, tente `--gl-es` ou `--renderer cpu` com um efeito disponível em CPU.
4. Se o CPU estiver pesado, aumente `--font-size`, reduza `--sim-fps`, use `--aa none`, `--no-trail` e `--glow 0` (quando aplicável).
5. Se houver artefatos no contour CPU, experimente `--no-patch`.
6. Se o fundo não ficar atrás dos ícones no GNOME Wayland, isso é a limitação conhecida do Mutter/Layer Shell descrita acima, não falta de instalar o pacote.
7. Para sair, use `Ctrl+C` no terminal onde o programa está rodando.


## 12. Asciiwall Control Center — interface gráfica

Extraia o pacote Standalone completo em `~/Documents/AsciiWall/`. Abra inicialmente com:

```bash
python3 ~/Documents/AsciiWall/asciiwall-gui.py
```

O painel possui abas Visual, Mouse, Avançado e Sistema, 12 cartões de paletas, seletores de cores e prévia animada ilustrativa (não é a renderização exata do shader). Use Aplicar / salvar para alterar um wallpaper já aberto. Opções marcadas com * e trocas entre CPU e GPU exigem reinício. O painel tenta recuperar os argumentos do motor Python em execução e combina-os com live.conf. Os botões de início e parada também detectam instâncias externas do usuário. Restaurar limpa live.conf. Campos de cor vazios usam a paleta.

No KDE Wayland, selecione captura `events` para interação local do mouse, caso `auto` deixe o mouse desligado. Isso pode interceptar cliques do desktop; se ocorrer, volte a `auto`. Reinicie o wallpaper após mudar a captura. Experimente `trail` ou `lantern`, raio 95 e dissipação 0.4 como ponto de partida.

## 13. Integração com o KDE Plasma (Fedora)

Os exemplos usam a pasta `/home/user/Documents/AsciiWall`. Em outro computador, ajuste o caminho e respeite maiúsculas e minúsculas. Não é necessário sudo.

### Adicionar ao menu de aplicativos

```bash
mkdir -p ~/.local/share/applications
cat > ~/.local/share/applications/asciiwall.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Asciiwall Control Center
Comment=Gerenciador de wallpaper ASCII animado
Exec=python3 /home/user/Documents/AsciiWall/asciiwall-gui.py
Path=/home/user/Documents/AsciiWall
Icon=preferences-desktop-wallpaper
Terminal=false
Categories=Settings;Utility;
StartupNotify=true
EOF
kbuildsycoca6
```

Pressione Super (Windows), pesquise por **Asciiwall Control Center** e abra o aplicativo. Clique com o botão direito para fixá-lo na barra de tarefas, se desejar. O terminal não precisa permanecer aberto.

### Iniciar o wallpaper automaticamente ao entrar no KDE

O bloco abaixo substitui o atalho de inicialização anterior, caso exista. O efeito inicial escolhido é Ribbon (GPU), com captura local do mouse.

```bash
mkdir -p ~/.config/autostart
cat > ~/.config/autostart/asciiwall.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=Asciiwall Wallpaper
Comment=Wallpaper ASCII animado
Exec=sh -c "sleep 3 && exec python3 /home/user/Documents/AsciiWall/asciiwall.py --effect ribbon --pointer events"
Path=/home/user/Documents/AsciiWall
Icon=preferences-desktop-wallpaper
Terminal=false
X-KDE-autostart-after=panel
EOF
```

Confira em **System Settings → Autostart**. O wallpaper inicia ao entrar na sessão gráfica, não antes do login. A GUI só abre quando solicitada. A restauração de todas as opções salvas após login ainda não foi validada; opções que exigem reinício podem precisar ser incluídas no Exec. Se houver interferência nos cliques, remova `--pointer events` ou substitua por `--pointer auto`.

### Nomes dos aplicativos

- **Asciiwall Control Center:** painel de configurações, disponível no menu.
- **Asciiwall Wallpaper:** motor de fundo, disponível na lista Autostart.

### Desativar inicialização automática

Remova apenas o atalho de inicialização (não apaga o programa nem o atalho do menu):

```bash
rm -f ~/.config/autostart/asciiwall.desktop
```

## 14. Limitação conhecida no KDE Plasma

O motor Standalone usa OpenGL direto e pode cobrir os ícones da área de trabalho mesmo na camada BACKGROUND. A captura `none` evita eventos locais, mas não resolve a ordem visual. O plugin KDE Native experimental foi retirado deste pacote por sua baixa fluidez e ausência de interação com o mouse. Se estiver ativo, selecione Image como tipo de wallpaper em cada monitor antes de iniciar o Standalone.

Consulte COMPATIBILITY.md e TROUBLESHOOTING.md.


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

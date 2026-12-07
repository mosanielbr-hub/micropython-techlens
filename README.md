# Tutorial: FIRA-Vision com MicroPython

Este tutorial ensina a receber no ESP32-S3 os dados que o modo **CORRIDA** calcula na HUSKYLENS. O processamento de imagem continua em C, dentro do K210 da câmera. A biblioteca `fira_vision.py` recebe os quadros binários pela UART e os transforma em objetos Python fáceis de usar.

Ela não envia vídeo nem pixels, não executa OpenCV e não controla o algoritmo da câmera. A câmera precisa estar usando um firmware FIRA-Vision com o modo CORRIDA e transmissão UART contínua.

> **Atenção:** instalar MicroPython no ESP32-S3 substitui o firmware Arduino atual. A página web Wi-Fi do FIRA-Vision deixará de funcionar nesse ESP32 até ser recriada em MicroPython.

## 1. Como os dados chegam

A HUSKYLENS captura a imagem, encontra as linhas e estima a trajetória em C. Depois transmite um quadro binário a cada captura, a **115200 baud, 8N1**. O ESP32-S3 só precisa receber e interpretar esses quadros; não envia consultas à câmera.

O fluxo é diferente do protocolo de comandos do firmware original documentado no projeto [Huskylens-micropython](https://github.com/mosanielbr-hub/Huskylens-micropython). Esta biblioteca é específica para o protocolo de telemetria do FIRA-Vision.

## 2. Ligação elétrica

| HUSKYLENS SEN0305 | ESP32-S3 |
| --- | --- |
| IO35 / UART1 TX | GPIO18 / RX |
| GND | GND |

Os sinais UART são de 3,3 V. Use GND comum. IO34 da câmera e GPIO17 do ESP32 ficam desconectados, pois a comunicação é unidirecional.

## 3. Preparar o ESP32-S3

1. Grave uma build MicroPython compatível com a sua placa ESP32-S3.
2. Copie `fira_vision.py` para `/lib/` no sistema de arquivos do ESP32, usando Thonny ou `mpremote`.
3. Reinicie o ESP32 e abra o REPL/terminal serial.
4. Ligue a UART da câmera ao ESP32 conforme a tabela acima e abra o modo CORRIDA.

Se já tiver um objeto `machine.UART` configurado, pode passá-lo diretamente para a biblioteca em vez de deixar `FiraVision` criar a UART.

## 4. Primeiro programa

Salve este programa como `main.py` no ESP32:

```python
from fira_vision import FiraVision

# UART2, 115200 baud, 8N1, GPIO18 como RX.
camera = FiraVision(rx=18)

while True:
    dados = camera.read(timeout_ms=1000)
    if dados is None:
        print("Ainda não chegou um quadro")
        continue

    print("Estado:", dados["state_name"])
    print("Borda esquerda:", dados["left_x"])
    print("Tracejada:", dados["dash_x"])
    print("Borda direita:", dados["right_x"])
    print("Trajetória central:", dados["center_x"])
    print("Curvatura:", dados["curvature"])
```

As posições são coordenadas X em pixels na imagem da câmera, normalmente **320 × 240**. Uma linha que não foi detectada tem valor `None`.

## 5. Usar os dados para decidir a direção

O estado resume quais linhas a câmera conseguiu identificar. Para o modo CORRIDA, os estados `2` e `3` também indicam o lado de correção:

```python
dados = camera.read(timeout_ms=1000)
if dados is not None:
    if dados["state"] == 1:
        comando = "seguir a trajetória"
    elif dados["state"] == 2:
        comando = "corrigir para a direita"
    elif dados["state"] == 3:
        comando = "corrigir para a esquerda"
    elif dados["state"] == 4:
        comando = "duas bordas visíveis; tracejada não detectada"
    elif dados["state"] in (5, 6):
        comando = "uma borda visível; procurar a pista e reduzir velocidade"
    else:
        comando = "nenhuma linha estável; procurar a pista"
    print(comando)
```

Este exemplo apenas produz texto. A biblioteca não aciona motores; conecte `comando`, `center_x` ou os pontos de trajetória ao controle do seu robô.

## 6. Referência das funções

### `FiraVision(...)`

Cria o receptor UART.

```python
camera = FiraVision(uart=None, rx=18, tx=None, uart_id=2,
                    baudrate=115200, timeout=0)
```

- `uart`: objeto UART pronto. Quando informado, os demais parâmetros de configuração são ignorados.
- `rx`: pino RX do ESP32 ligado ao TX da câmera; padrão `18`.
- `tx`: pino TX opcional. O protocolo atual é somente de recepção; padrão `None`.
- `uart_id`: identificador da UART MicroPython; padrão `2`.
- `baudrate`: velocidade serial; deve corresponder à câmera e por padrão é `115200`.
- `timeout`: timeout da UART em milissegundos; padrão `0`.

Se `machine.UART` não existir (por exemplo, ao importar no computador), a inicialização gera `FiraVisionError`.

### `camera.poll()`

Lê os bytes já disponíveis sem esperar. Retorna o próximo dicionário de dados completo ou `None` se ainda não há quadro. Chame periodicamente dentro do seu loop principal.

```python
dados = camera.poll()
if dados is not None:
    print(dados["center_x"])
```

### `camera.read(timeout_ms=0)`

Espera até o limite indicado por `timeout_ms` por um quadro novo. Com `0` ou valor negativo, não espera e funciona como `poll()`. Se o prazo acabar sem quadro, retorna `None`.

```python
dados = camera.read(timeout_ms=500)
```

### `camera.get_data(timeout_ms=0)`

Tenta obter um quadro novo usando `read()`. Se nenhum chegar, retorna o último quadro decodificado; se nunca recebeu um quadro, retorna `None`.

Use `is_fresh()` junto com esse método quando não quiser tomar decisões com dados antigos:

```python
dados = camera.get_data()
if dados is not None and camera.is_fresh(300):
    print("Dado recente:", dados["state_name"])
```

### `camera.is_fresh(max_age_ms=1000)`

Retorna `True` se o último quadro foi recebido há no máximo `max_age_ms` milissegundos. Retorna `False` antes de chegar o primeiro quadro.

### `FiraVision.crc16(data, start=0, end=None)`

Calcula o CRC-16/CCITT-FALSE usado para detectar quadros UART corrompidos. É uma função de baixo nível para diagnóstico e inspeção de protocolo; normalmente você não precisa chamá-la.

Os métodos `_u16()`, `_i16()` e `_u32()` convertem inteiros little-endian do pacote. `_decode(frame)` valida e converte um quadro binário em dicionário. São auxiliares internos chamados pelo receptor; o sublinhado indica que não fazem parte da API estável para programas de usuário.

### `FiraVisionError`

Exceção da biblioteca para erros de configuração, como tentar criar o receptor fora do MicroPython sem passar um objeto UART. Erros elétricos ou de UART também podem ser reportados pelo próprio driver `machine.UART` da placa.

## 7. Campos do dicionário retornado

Cada chamada bem-sucedida de `poll()` ou `read()` retorna um dicionário:

| Chave | Tipo/unidade | Significado |
| --- | --- | --- |
| `sequence` | inteiro | Número de sequência do quadro UART. |
| `frame` | inteiro | Número do quadro processado pela câmera. |
| `width`, `height` | pixels | Dimensões da imagem processada. |
| `left_x` | pixels ou `None` | Posição X da borda esquerda. |
| `dash_x` | pixels ou `None` | Posição X da linha tracejada central. |
| `right_x` | pixels ou `None` | Posição X da borda direita. |
| `center_x` | pixels ou `None` | Posição X da trajetória estimada. |
| `curvature` | pixels assinados ou `None` | Estimativa de curvatura; sinal indica direção conforme orientação da imagem. |
| `confidence` | porcentagem, 0–100 | Confiança reportada pelo detector. |
| `state` | inteiro, 0–6 | Código numérico do estado das linhas. |
| `state_name` | texto | Nome legível correspondente ao estado. |
| `trajectory` | lista de quatro X | Amostras da trajetória em diferentes alturas; cada ponto pode ser `None`. |
| `received_ms` | milissegundos | Instante local de recepção, usado por `is_fresh()`. |

As coordenadas são X horizontais da imagem. Os quatro itens de `trajectory` são amostras da trajetória, não posições físicas em milímetros nem tempos futuros.

## 8. Estados do modo CORRIDA

| `state` | `state_name` | Detecções | Interpretação sugerida |
| ---: | --- | --- | --- |
| 0 | `none` | Nenhuma linha estável | Perder pista; procurar as linhas com cautela. |
| 1 | `full` | Borda esquerda, tracejada e borda direita | Pista completa; usar a trajetória estimada. |
| 2 | `left_and_dash` | Borda esquerda e linha tracejada | Corrigir para a direita. |
| 3 | `dash_and_right` | Linha tracejada e borda direita | Corrigir para a esquerda. |
| 4 | `both_edges` | Duas bordas, sem tracejada | Usar as bordas para manter o centro. |
| 5 | `left_only` | Só a borda esquerda | A câmera vê uma borda; buscar a outra linha. |
| 6 | `right_only` | Só a borda direita | A câmera vê uma borda; buscar a outra linha. |

Algumas coordenadas podem estar preenchidas nos estados parciais, outras serão `None`. Sempre verifique `state` e os campos antes de usá-los no controle.

## 9. Contadores para diagnóstico

O objeto mantém três contadores cumulativos desde a inicialização:

- `camera.frames_received`: quadros completos e válidos decodificados.
- `camera.invalid_frames`: quadros rejeitados por cabeçalho, tamanho, origem ou CRC incorretos.
- `camera.bytes_received`: bytes lidos da UART, inclusive bytes de quadros inválidos.
- `camera.last_frame`: último dicionário válido ou `None` se nenhum chegou.

Exemplo para verificar a conexão:

```python
print("quadros:", camera.frames_received)
print("inválidos:", camera.invalid_frames)
print("bytes UART:", camera.bytes_received)
print("quadro recente:", camera.is_fresh())
```

Se `bytes_received` ficar em zero, confira TX da câmera → RX do ESP32, GND comum e o modo CORRIDA. Se os bytes aumentarem, mas `frames_received` não, confira baudrate e se a câmera está usando firmware FIRA-Vision com o protocolo de transmissão.

## 10. Constantes do protocolo

Os parâmetros de enquadramento ficam disponíveis na classe `FiraVision`: `BAUDRATE` (115200), `HEADER` (`b"HK"`), `VERSION` (1), `OP_RESULT` (`0x82`), `SOURCE_CORRIDA` (6), `MAX_ITEMS` (8), `FRAME_TIMEOUT_MS` (250) e `STATE_NAMES` (mapa de códigos para nomes).

Não é necessário alterar essas constantes para o uso normal. Elas documentam o contrato entre o firmware C da câmera e o decodificador MicroPython.

## 11. Exemplo completo e limitações

Veja [`example_corrida.py`](example_corrida.py) para um loop completo com leitura, estados e decisão demonstrativa. O exemplo não comanda motores.

Esta versão só recebe e decodifica dados. Não troca algoritmo da câmera, não envia comandos, não lê microSD e não transmite imagens. A integração foi conferida contra o protocolo binário do firmware FIRA-Vision; ainda é necessário validar o módulo executando em um ESP32-S3 com MicroPython.

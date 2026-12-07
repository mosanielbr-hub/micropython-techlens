# Biblioteca MicroPython do FIRA-Vision

`fira_vision.py` recebe e decodifica no ESP32-S3 os resultados já processados pelo modo CORRIDA da HUSKYLENS. O processamento da câmera continua em C no K210; a biblioteca não transporta imagens nem substitui o firmware da câmera.

O repositório [Huskylens-micropython](https://github.com/mosanielbr-hub/Huskylens-micropython) implementa o protocolo de comandos do firmware original. Esta biblioteca fala o protocolo binário próprio do FIRA-Vision, que transmite quadros continuamente a 115200 baud; por isso ela não é compatível com o firmware original.

## Ligação

| HUSKYLENS | ESP32-S3 |
| --- | --- |
| IO35 / UART1 TX | GPIO18 / RX |
| GND | GND |

Os sinais são 3,3 V. IO34 e GPIO17 não são usados: o ESP32 recebe os dados sem consultar a câmera.

## Instalação e uso

Grave uma build MicroPython compatível com ESP32-S3 no microcontrolador e copie `fira_vision.py` para `/lib/` usando `mpremote` ou Thonny. Essa etapa substitui o firmware Arduino atual do ESP32-S3 e, portanto, a página Wi-Fi servida por ele deixa de rodar até ser portada também.

```python
from fira_vision import FiraVision

camera = FiraVision(rx=18)
while True:
    dados = camera.read(timeout_ms=1000)
    if dados is None:
        print("Sem quadro recente")
        continue
    print(dados["state_name"], dados["left_x"], dados["dash_x"],
          dados["right_x"], dados["center_x"], dados["curvature"])
```

O exemplo completo está em `example_corrida.py`. Também é possível fornecer um objeto UART já criado: `FiraVision(uart=uart)`. `poll()` não espera; `read(timeout_ms)` aguarda até o limite informado. Cada quadro é um dicionário com posições em pixels (320×240), estado, curvatura, confiança, quatro amostras da trajetória, número do quadro e sequência UART. Uma linha ausente é representada por `None`.

Estados: `full` (três linhas), `left_and_dash`, `dash_and_right`, `both_edges`, `left_only`, `right_only` ou `none`.

## Protocolo e testes

O receptor valida o cabeçalho `HK`, versão, opcode, tamanho, origem CORRIDA, itens e CRC-16/CCITT-FALSE, e ressincroniza o fluxo em caso de bytes inválidos. Contadores disponíveis: `frames_received`, `invalid_frames` e `bytes_received`.

Esta primeira versão decodifica os quadros recebidos; não envia comandos para mudar o modo da câmera. A integração foi conferida contra o formato binário do firmware FIRA-Vision. O módulo deve ser validado no ESP32-S3 com MicroPython antes de uso no robô; o firmware MicroPython do ESP32-S3 ainda não foi gravado.

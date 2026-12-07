"""Example: read the FIRA-Vision CORRIDA stream on an ESP32-S3."""

from fira_vision import FiraVision

# Camera IO35/TX -> ESP32-S3 GPIO18/RX; connect GND between boards.
camera = FiraVision(rx=18)

while True:
    data = camera.read(timeout_ms=1000)
    if data is None:
        print("Sem quadro novo; UART bytes:", camera.bytes_received)
        continue

    print("estado:", data["state_name"], "quadro:", data["frame"])
    print("borda esquerda:", data["left_x"], "tracejada:", data["dash_x"])
    print("borda direita:", data["right_x"], "trajetória:", data["center_x"])
    print("curvatura:", data["curvature"], "pontos:", data["trajectory"])

    # Exemplo de decisão para seu controle de direção:
    if data["state"] == 2:       # borda esquerda + tracejada
        direction = "corrigir para a direita"
    elif data["state"] == 3:     # tracejada + borda direita
        direction = "corrigir para a esquerda"
    elif data["state"] == 1:     # as três linhas
        direction = "seguir trajetória"
    else:
        direction = "reduzir velocidade / procurar pista"
    print(direction)

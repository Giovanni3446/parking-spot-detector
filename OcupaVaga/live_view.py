import os
import sys
import json
import csv
from datetime import datetime, timedelta

import cv2
import numpy as np

VIDEO_PADRAO = "estacionamento.mp4"

LARGURA_MAXIMA = 1280
THRESHOLD_BORDAS = 0.20
INTERVALO_ANALISE_SEG = 2
COR_LIVRE = (0, 200, 0)
COR_OCUPADA = (0, 0, 220)
COR_HUD_FUNDO = (0, 0, 0)
COR_HUD_TEXTO = (255, 255, 255)


def redimensionar(frame, largura_maxima=LARGURA_MAXIMA):
    altura, largura = frame.shape[:2]
    if largura <= largura_maxima:
        return frame
    escala = largura_maxima / largura
    novo_tamanho = (largura_maxima, int(altura * escala))
    return cv2.resize(frame, novo_tamanho, interpolation=cv2.INTER_AREA)


def carregar_vagas(caminho="spots.json"):
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            vagas = json.load(f)
    except FileNotFoundError:
        print(f"Não encontrei o arquivo {caminho}.")
        print("Rode o grid_selector.py (ou spot_selector.py) primeiro para marcar as vagas.")
        sys.exit(1)

    if not vagas:
        print(f"O arquivo {caminho} está vazio (nenhuma vaga marcada).")
        sys.exit(1)

    caminho_completo = os.path.abspath(caminho)
    modificado_em = datetime.fromtimestamp(os.path.getmtime(caminho)).strftime("%d/%m/%Y %H:%M:%S")
    print(f"Carregando: {caminho_completo}")
    print(f"Última vez que foi salvo: {modificado_em}")
    print(f"{len(vagas)} vagas encontradas nesse arquivo.")

    return vagas


def mascara_da_vaga(shape, pontos):
    mascara = np.zeros(shape[:2], dtype=np.uint8)
    poligono = np.array(pontos, dtype=np.int32)
    cv2.fillPoly(mascara, [poligono], 255)
    return mascara


def status_da_vaga(frame_cinza, vaga, limite):
    bordas = cv2.Canny(frame_cinza, 50, 150)
    bordas_na_vaga = cv2.bitwise_and(bordas, vaga["mascara"])
    qtd_bordas = int(np.sum(bordas_na_vaga > 0))
    proporcao = qtd_bordas / max(vaga["area"], 1)
    return "ocupada" if proporcao >= limite else "livre"


def desenhar_hud(frame, total, livres, ocupadas, limite):
    texto = f"Vagas: {total}   Livres: {livres}   Ocupadas: {ocupadas}   Limite: {limite:.2f} (+/-)"
    (largura_texto, altura_texto), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)
    cv2.rectangle(frame, (10, 10), (30 + largura_texto, 20 + altura_texto + 15), COR_HUD_FUNDO, -1)
    cv2.putText(frame, texto, (20, 20 + altura_texto), cv2.FONT_HERSHEY_SIMPLEX, 0.8, COR_HUD_TEXTO, 2)


def main():
    video_path = sys.argv[1] if len(sys.argv) >= 2 else VIDEO_PADRAO
    vagas = carregar_vagas()

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Não consegui abrir o vídeo em: {video_path}")
        print("Verifique se o caminho e o nome do arquivo estão corretos.")
        return

    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    delay_ms = max(1, int(1000 / fps))
    pular_frames = max(1, int(fps * INTERVALO_ANALISE_SEG))

    ok, primeiro_frame = cap.read()
    if not ok:
        print("Consegui abrir o vídeo, mas não consegui ler nenhum frame dele.")
        return
    primeiro_frame = redimensionar(primeiro_frame)

    for vaga in vagas:
        vaga["mascara"] = mascara_da_vaga(primeiro_frame.shape, vaga["pontos"])
        vaga["area"] = int(np.sum(vaga["mascara"] > 0))
        vaga["status_atual"] = "livre"
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    inicio = datetime.now()
    linhas_log = []
    frame_idx = 0
    pausado = False
    limite_atual = THRESHOLD_BORDAS
    frame_exibido = primeiro_frame.copy()

    cv2.namedWindow("OcupaVaga - Monitoramento ao vivo")

    while True:
        if not pausado:
            ok, frame = cap.read()
            if not ok:
                break
            frame = redimensionar(frame)

            if frame_idx % pular_frames == 0:
                frame_cinza = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                tempo_video_seg = frame_idx / fps
                timestamp = inicio + timedelta(seconds=tempo_video_seg)

                for vaga in vagas:
                    vaga["status_atual"] = status_da_vaga(frame_cinza, vaga, limite_atual)
                    linhas_log.append({
                        "timestamp": timestamp.isoformat(),
                        "vaga_id": vaga["id"],
                        "status": vaga["status_atual"],
                    })

            frame_idx += 1
            frame_exibido = frame.copy()

        livres = sum(1 for v in vagas if v["status_atual"] == "livre")
        ocupadas = len(vagas) - livres

        saida = frame_exibido.copy()
        for vaga in vagas:
            cor = COR_LIVRE if vaga["status_atual"] == "livre" else COR_OCUPADA
            pts = np.array(vaga["pontos"], dtype=np.int32)
            cv2.polylines(saida, [pts], isClosed=True, color=cor, thickness=2)

        desenhar_hud(saida, len(vagas), livres, ocupadas, limite_atual)
        cv2.imshow("OcupaVaga - Monitoramento ao vivo", saida)

        tecla = cv2.waitKey(delay_ms) & 0xFF
        if tecla == ord("q"):
            print("Encerrado pelo usuário.")
            break
        elif tecla == ord(" "):
            pausado = not pausado
        elif tecla in (ord("+"), ord("=")):
            limite_atual = round(min(limite_atual + 0.01, 1.0), 2)
            print(f"Limite ajustado para {limite_atual:.2f}")
        elif tecla == ord("-"):
            limite_atual = round(max(limite_atual - 0.01, 0.0), 2)
            print(f"Limite ajustado para {limite_atual:.2f}")

    cap.release()
    cv2.destroyAllWindows()

    with open("log_ocupacao.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["timestamp", "vaga_id", "status"])
        writer.writeheader()
        writer.writerows(linhas_log)

    print(f"Análise concluída. {len(vagas)} vagas monitoradas.")
    print(f"{len(linhas_log)} registros salvos em log_ocupacao.csv")
    print("Agora rode: python generate_report.py")


if __name__ == "__main__":
    main()

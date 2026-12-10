import sys
import json
import math

import cv2
import numpy as np
VIDEO_PADRAO = "estacionamento.mp4"
LARGURA_MAXIMA = 1280
LARGURA_MINIMA_VAGA_PX = 25
ENTER_KEYS = (13, 10)
BACKSPACE_KEYS = (8, 127)

pontos_fileira_atual = []
fileiras = []
digitando = False
texto_digitado = ""
vagas_sugeridas_preview = []


def redimensionar(frame, largura_maxima=LARGURA_MAXIMA):
    altura, largura = frame.shape[:2]
    if largura <= largura_maxima:
        return frame
    escala = largura_maxima / largura
    novo_tamanho = (largura_maxima, int(altura * escala))
    return cv2.resize(frame, novo_tamanho, interpolation=cv2.INTER_AREA)


def clique_mouse_marcacao(event, x, y, flags, param):
    if event == cv2.EVENT_LBUTTONDOWN and not digitando:
        pontos_fileira_atual.append([x, y])


def distancia(p1, p2):
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def interpolar(p1, p2, fracao):
    return [p1[0] + (p2[0] - p1[0]) * fracao, p1[1] + (p2[1] - p1[1]) * fracao]


def dividir_fileira_em_vagas(cantos, qtd, id_inicial):
    tl, tr, br, bl = cantos
    vagas = []
    for i in range(qtd):
        f0, f1 = i / qtd, (i + 1) / qtd
        te, td = interpolar(tl, tr, f0), interpolar(tl, tr, f1)
        bd, be = interpolar(bl, br, f1), interpolar(bl, br, f0)
        vagas.append({
            "id": f"vaga_{id_inicial + i}",
            "pontos": [[int(te[0]), int(te[1])], [int(td[0]), int(td[1])],
                       [int(bd[0]), int(bd[1])], [int(be[0]), int(be[1])]],
        })
    return vagas


def detectar_vagas_automaticamente(frame_cinza, cantos, id_inicial):
    tl, tr, br, bl = [np.float32(p) for p in cantos]
    largura_dst = max(int(max(distancia(tl, tr), distancia(bl, br))), 10)
    altura_dst = max(int(max(distancia(tl, bl), distancia(tr, br))), 10)

    pontos_src = np.float32([tl, tr, br, bl])
    pontos_dst = np.float32([[0, 0], [largura_dst, 0], [largura_dst, altura_dst], [0, altura_dst]])
    M = cv2.getPerspectiveTransform(pontos_src, pontos_dst)
    M_inv = cv2.getPerspectiveTransform(pontos_dst, pontos_src)

    warp = cv2.warpPerspective(frame_cinza, M, (largura_dst, altura_dst))
    _, binario = cv2.threshold(warp, 165, 255, cv2.THRESH_BINARY)
    perfil = np.sum(binario > 0, axis=0).astype(float)

    janela = max(3, largura_dst // 100)
    perfil_suave = np.convolve(perfil, np.ones(janela) / janela, mode="same")

    limiar = perfil_suave.mean() + perfil_suave.std() * 0.6
    distancia_min = max(LARGURA_MINIMA_VAGA_PX, largura_dst // 40)

    picos = []
    for i in range(1, len(perfil_suave) - 1):
        if perfil_suave[i] >= limiar and perfil_suave[i] >= perfil_suave[i - 1] and perfil_suave[i] >= perfil_suave[i + 1]:
            if not picos or (i - picos[-1]) >= distancia_min:
                picos.append(i)

    limites = [0] + picos + [largura_dst]
    limites_f = [limites[0]]
    for x in limites[1:]:
        if x - limites_f[-1] >= LARGURA_MINIMA_VAGA_PX:
            limites_f.append(x)
    if limites_f[-1] != largura_dst:
        limites_f[-1] = largura_dst

    if len(limites_f) < 2:
        return [], 0

    vagas = []
    for i in range(len(limites_f) - 1):
        x0, x1 = limites_f[i], limites_f[i + 1]
        cantos_warp = np.float32([[[x0, 0]], [[x1, 0]], [[x1, altura_dst]], [[x0, altura_dst]]])
        cantos_orig = cv2.perspectiveTransform(cantos_warp, M_inv).reshape(4, 2)
        vagas.append({"id": f"vaga_{id_inicial + i}", "pontos": [[int(p[0]), int(p[1])] for p in cantos_orig]})

    return vagas, len(vagas)


def fase_marcacao(frame, frame_cinza):
    global digitando, texto_digitado, vagas_sugeridas_preview

    cv2.namedWindow("Marque as fileiras")
    cv2.setMouseCallback("Marque as fileiras", clique_mouse_marcacao)

    print("Clique nos 4 cantos do bloco/fileira: sup-esq, sup-dir, inf-dir, inf-esq.")
    print("Se a fileira for cortada por rua/cruzamento, marque cada lado separado!")
    print("Aperte 'f' quando terminar todas as fileiras, ou 'q' pra sair sem salvar.")

    while True:
        preview = frame.copy()

        for fileira in fileiras:
            for vaga in fileira["vagas_geradas"]:
                pts = vaga["pontos"]
                for j in range(4):
                    cv2.line(preview, tuple(pts[j]), tuple(pts[(j + 1) % 4]), (0, 255, 0), 1)

        for p in pontos_fileira_atual:
            cv2.circle(preview, tuple(p), 5, (0, 0, 255), -1)

        if digitando:
            for vaga in vagas_sugeridas_preview:
                pts = vaga["pontos"]
                for j in range(4):
                    cv2.line(preview, tuple(pts[j]), tuple(pts[(j + 1) % 4]), (0, 255, 255), 1)
            cv2.rectangle(preview, (10, 10), (640, 55), (0, 0, 0), -1)
            cv2.putText(preview, f"Vagas detectadas: {texto_digitado}_  (Enter aceita, digite p/ corrigir)",
                        (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

        cv2.imshow("Marque as fileiras", preview)
        tecla = cv2.waitKey(20) & 0xFF

        if not digitando and len(pontos_fileira_atual) == 4:
            id_inicial = sum(len(f["vagas_geradas"]) for f in fileiras) + 1
            vagas_sugeridas_preview, qtd = detectar_vagas_automaticamente(frame_cinza, pontos_fileira_atual, id_inicial)
            texto_digitado = str(qtd) if qtd > 0 else ""
            digitando = True
            continue

        if digitando:
            if tecla in ENTER_KEYS:
                id_inicial = sum(len(f["vagas_geradas"]) for f in fileiras) + 1
                if texto_digitado.isdigit() and int(texto_digitado) > 0:
                    qtd = int(texto_digitado)
                    vagas_geradas = vagas_sugeridas_preview if qtd == len(vagas_sugeridas_preview) \
                        else dividir_fileira_em_vagas(pontos_fileira_atual.copy(), qtd, id_inicial)
                    fileiras.append({"vagas_geradas": vagas_geradas})
                    print(f"Bloco registrado com {qtd} vagas. Total até agora: {id_inicial + qtd - 1}.")
                else:
                    print("Número inválido, marque esse bloco de novo.")
                pontos_fileira_atual.clear()
                vagas_sugeridas_preview = []
                texto_digitado = ""
                digitando = False
            elif tecla in BACKSPACE_KEYS:
                texto_digitado = texto_digitado[:-1]
            elif tecla < 256 and chr(tecla).isdigit():
                texto_digitado += chr(tecla)
            continue

        if tecla in (ord("f"), ord("s")):
            cv2.destroyWindow("Marque as fileiras")
            return True
        elif tecla == ord("q"):
            if fileiras:
                print("Saindo SEM salvar — o spots.json antigo (se existir) continua valendo.")
            cv2.destroyAllWindows()
            return False


def altura_media_vaga(vaga):
    pts = vaga["pontos"]
    return (distancia(pts[0], pts[3]) + distancia(pts[1], pts[2])) / 2


def centro_vaga(vaga):
    pts = np.array(vaga["pontos"])
    return pts.mean(axis=0)


def fase_revisao(frame):
    todas_vagas = [v for f in fileiras for v in f["vagas_geradas"]]
    selecionado = {"indice": None}

    def clique_revisao(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            for i, vaga in enumerate(todas_vagas):
                pts = np.array(vaga["pontos"], dtype=np.int32)
                if cv2.pointPolygonTest(pts, (x, y), False) >= 0:
                    selecionado["indice"] = i
                    return
            selecionado["indice"] = None

    cv2.namedWindow("Revisao - confira antes de salvar")
    cv2.setMouseCallback("Revisao - confira antes de salvar", clique_revisao)

    print("\n--- MODO DE REVISÃO ---")
    print("Clique numa vaga pra selecionar. 'd' apaga, 'm' funde com a vizinha da direita.")
    print("'s' salva em spots.json. 'q' sai sem salvar.")

    while True:
        preview = frame.copy()
        for i, vaga in enumerate(todas_vagas):
            pts = np.array(vaga["pontos"], dtype=np.int32)
            cor = (0, 255, 255) if i == selecionado["indice"] else (0, 255, 0)
            espessura = 2 if i == selecionado["indice"] else 1
            cv2.polylines(preview, [pts], True, cor, espessura)
            centro = centro_vaga(vaga).astype(int)
            cv2.putText(preview, str(i + 1), tuple(centro), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (255, 255, 255), 1)

        cv2.rectangle(preview, (10, 10), (520, 40), (0, 0, 0), -1)
        cv2.putText(preview, f"{len(todas_vagas)} vagas | d=apagar  m=fundir  s=salvar  q=sair",
                    (18, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        cv2.imshow("Revisao - confira antes de salvar", preview)
        tecla = cv2.waitKey(20) & 0xFF

        if tecla == ord("d") and selecionado["indice"] is not None:
            todas_vagas.pop(selecionado["indice"])
            selecionado["indice"] = None

        elif tecla == ord("m") and selecionado["indice"] is not None:
            i = selecionado["indice"]
            if i + 1 < len(todas_vagas):
                a, b = todas_vagas[i], todas_vagas[i + 1]
                if abs(centro_vaga(a)[1] - centro_vaga(b)[1]) < altura_media_vaga(a) * 0.6:
                    novo = {
                        "id": a["id"],
                        "pontos": [a["pontos"][0], b["pontos"][1], b["pontos"][2], a["pontos"][3]],
                    }
                    todas_vagas[i] = novo
                    todas_vagas.pop(i + 1)
                    print(f"Vaga {i+1} fundida com a próxima.")
                else:
                    print("Essas duas vagas não parecem estar na mesma fileira — fusão cancelada.")
            else:
                print("Não há vaga à direita pra fundir.")

        elif tecla == ord("s"):
            for i, vaga in enumerate(todas_vagas, start=1):
                vaga["id"] = f"vaga_{i}"
            with open("spots.json", "w", encoding="utf-8") as f:
                json.dump(todas_vagas, f, ensure_ascii=False, indent=2)
            print(f"{len(todas_vagas)} vagas salvas em spots.json")
            break

        elif tecla == ord("q"):
            print("Saindo SEM salvar — o spots.json antigo (se existir) continua valendo.")
            break

    cv2.destroyAllWindows()


def main():
    video_path = sys.argv[1] if len(sys.argv) >= 2 else VIDEO_PADRAO
    cap = cv2.VideoCapture(video_path)
    ok, frame = cap.read()
    cap.release()

    if not ok:
        print(f"Não consegui ler o vídeo em: {video_path}")
        print("Verifique se o caminho e o nome do arquivo estão corretos.")
        return

    frame = redimensionar(frame)
    frame_cinza = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    if fase_marcacao(frame, frame_cinza):
        fase_revisao(frame)


if __name__ == "__main__":
    main()

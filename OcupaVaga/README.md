# OcupaVaga

Detecta vagas de estacionamento ocupadas ou livres a partir de um vídeo, usando detecção de bordas (OpenCV), e gera um relatório em Excel.

## Instalação

```
pip install -r requirements.txt
```

## Como usar

1. Coloque o vídeo na pasta como `estacionamento.mp4` (ou passe o caminho como argumento).
2. Marque as vagas:
   ```
   python grid_selector.py
   ```
   Gera o `spots.json`.
3. Analise o vídeo (escolha um):
   ```
   python live_view.py        # com janela ao vivo e ajuste do limite (+/-)
   python parking_monitor.py  # sem janela, mais rápido
   ```
   Gera o `log_ocupacao.csv`.
4. Gere o relatório:
   ```
   python generate_report.py
   ```
   Gera o `relatorio_mensal.xlsx` com resumo, ranking de vagas, tendência por hora e mapa de calor.

## Observações

- Os timestamps do log são calculados a partir do horário em que o script foi executado somado ao tempo do vídeo.
- `INTERVALO_ANALISE_SEG` precisa ter o mesmo valor em `live_view.py`, `parking_monitor.py` e `generate_report.py`.
- A pasta `exemplo/` tem arquivos de saída de exemplo.

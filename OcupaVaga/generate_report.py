import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.utils import get_column_letter
ARQUIVO_LOG = "log_ocupacao.csv"
ARQUIVO_SAIDA = "relatorio_mensal.xlsx"
INTERVALO_ANALISE_SEG = 2


def carregar_dados():
    df = pd.read_csv(ARQUIVO_LOG, parse_dates=["timestamp"])
    df["hora"] = df["timestamp"].dt.hour
    df["dia"] = df["timestamp"].dt.date
    df["ocupada"] = (df["status"] == "ocupada").astype(int)
    return df


def calcular_metricas(df):
    total_vagas = df["vaga_id"].nunique()


    taxa_media = df["ocupada"].mean()


    ultimo_status = df.sort_values("timestamp").groupby("vaga_id").tail(1)
    disponiveis = int((ultimo_status["status"] == "livre").sum())
    indisponiveis = int((ultimo_status["status"] == "ocupada").sum())


    tempo_por_vaga = (
        df.groupby("vaga_id")["ocupada"].sum() * INTERVALO_ANALISE_SEG / 60
    ).sort_values(ascending=False)


    ocupacao_por_hora = df.groupby("hora")["ocupada"].mean()


    tabela_vaga_dia = df.pivot_table(index="vaga_id", columns="dia", values="ocupada", aggfunc="mean")

    return {
        "total_vagas": total_vagas,
        "taxa_media": taxa_media,
        "disponiveis": disponiveis,
        "indisponiveis": indisponiveis,
        "tempo_por_vaga": tempo_por_vaga,
        "ocupacao_por_hora": ocupacao_por_hora,
        "tabela_vaga_dia": tabela_vaga_dia,
    }


def aba_resumo(wb, m):
    ws = wb.active
    ws.title = "Resumo"
    ws.append(["Métrica", "Valor"])
    ws.append(["Total de vagas", m["total_vagas"]])
    ws.append(["Taxa média de ocupação", f"{m['taxa_media']:.1%}"])
    ws.append(["Vagas disponíveis (última leitura)", m["disponiveis"]])
    ws.append(["Vagas indisponíveis (última leitura)", m["indisponiveis"]])


    ws.append([])
    ws.append(["Status", "Quantidade"])
    linha_base = ws.max_row
    ws.append(["Disponíveis", m["disponiveis"]])
    ws.append(["Indisponíveis", m["indisponiveis"]])

    pizza = PieChart()
    pizza.title = "Disponibilidade atual"
    dados = Reference(ws, min_col=2, min_row=linha_base, max_row=linha_base + 2)
    categorias = Reference(ws, min_col=1, min_row=linha_base + 1, max_row=linha_base + 2)
    pizza.add_data(dados, titles_from_data=True)
    pizza.set_categories(categorias)
    ws.add_chart(pizza, "D2")


def aba_ranking(wb, m):
    ws = wb.create_sheet("Ranking de Vagas")
    ws.append(["Vaga", "Minutos ocupada no período"])
    for vaga_id, minutos in m["tempo_por_vaga"].items():
        ws.append([vaga_id, round(minutos, 1)])

    grafico = BarChart()
    grafico.title = "Vagas mais utilizadas (minutos ocupada)"
    grafico.y_axis.title = "Minutos"
    dados = Reference(ws, min_col=2, min_row=1, max_row=ws.max_row)
    categorias = Reference(ws, min_col=1, min_row=2, max_row=ws.max_row)
    grafico.add_data(dados, titles_from_data=True)
    grafico.set_categories(categorias)
    ws.add_chart(grafico, "D2")


def aba_tendencia_horaria(wb, m):
    ws = wb.create_sheet("Tendência por Hora")
    ws.append(["Hora do dia", "Taxa de ocupação"])
    for hora, taxa in m["ocupacao_por_hora"].items():
        ws.append([int(hora), round(float(taxa), 3)])

    grafico = LineChart()
    grafico.title = "Ocupação média por hora (identifica horário de pico)"
    grafico.y_axis.title = "Taxa de ocupação"
    dados = Reference(ws, min_col=2, min_row=1, max_row=ws.max_row)
    categorias = Reference(ws, min_col=1, min_row=2, max_row=ws.max_row)
    grafico.add_data(dados, titles_from_data=True)
    grafico.set_categories(categorias)
    ws.add_chart(grafico, "D2")


def aba_mapa_de_calor(wb, m):
    ws = wb.create_sheet("Mapa de Calor")
    tabela = m["tabela_vaga_dia"]

    ws.append(["Vaga"] + [str(d) for d in tabela.columns])
    for vaga_id, linha in tabela.iterrows():
        ws.append([vaga_id] + [round(float(v), 2) if pd.notna(v) else 0 for v in linha])

    n_linhas = ws.max_row
    n_colunas = ws.max_column
    intervalo = f"B2:{get_column_letter(n_colunas)}{n_linhas}"

    regra_cores = ColorScaleRule(
        start_type="min", start_color="63BE7B",
        mid_type="percentile", mid_value=50, mid_color="FFEB84",
        end_type="max", end_color="F8696B",
    )
    ws.conditional_formatting.add(intervalo, regra_cores)


def main():
    df = carregar_dados()
    m = calcular_metricas(df)

    wb = Workbook()
    aba_resumo(wb, m)
    aba_ranking(wb, m)
    aba_tendencia_horaria(wb, m)
    aba_mapa_de_calor(wb, m)
    wb.save(ARQUIVO_SAIDA)

    print(f"Relatório gerado: {ARQUIVO_SAIDA}")


if __name__ == "__main__":
    main()

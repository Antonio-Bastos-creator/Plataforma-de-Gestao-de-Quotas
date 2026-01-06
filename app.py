import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime
import os
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# =============================
#  BASE DE DADOS
# =============================
conn = sqlite3.connect("clube.db")
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS socios(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT,
    numero TEXT,
    contacto TEXT,
    email TEXT,
    ativo INTEGER
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS quotas(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    socio_id INTEGER,
    mes TEXT,
    ano INTEGER,
    pago INTEGER
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS configuracoes(
    chave TEXT PRIMARY KEY,
    valor TEXT
)
""")

conn.commit()

# =============================
#  FUNÇÕES AUXILIARES
# =============================
def get_config(key, default):
    cursor.execute("SELECT valor FROM configuracoes WHERE chave=?", (key,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute("INSERT INTO configuracoes VALUES (?,?)", (key, default))
    conn.commit()
    return default

def set_config(key, value):
    cursor.execute("REPLACE INTO configuracoes VALUES (?,?)", (key, value))
    conn.commit()

def adicionar_socio(nome, numero, contacto, email):
    cursor.execute(
        "INSERT INTO socios VALUES (NULL,?,?,?,?,1)",
        (nome, numero, contacto, email)
    )
    conn.commit()

def listar_socios():
    return pd.read_sql_query("SELECT * FROM socios", conn)

def apagar_todos_socios():
    cursor.execute("DELETE FROM socios")
    cursor.execute("DELETE FROM quotas")
    conn.commit()

def apagar_socio(id_socio):
    cursor.execute("DELETE FROM socios WHERE id=?", (id_socio,))
    cursor.execute("DELETE FROM quotas WHERE socio_id=?", (id_socio,))
    conn.commit()

def contar_atrasos(socio_id):
    cursor.execute(
        "SELECT COUNT(*) FROM quotas WHERE socio_id=? AND pago=0",
        (socio_id,)
    )
    return cursor.fetchone()[0]

def atualizar_status(limite_atrasos):
    socios = listar_socios()
    for _, s in socios.iterrows():
        atrasos = contar_atrasos(s["id"])
        ativo = 0 if atrasos >= limite_atrasos else 1
        cursor.execute("UPDATE socios SET ativo=? WHERE id=?", (ativo, s["id"]))
    conn.commit()

def importar_socios_de_csv(uploaded_file):
    """
    Lê CSV exportado do Excel com colunas:
    Nome, Numero, Contacto, Email (não interessa maiúsculas/minúsculas).
    """
    df = pd.read_csv(uploaded_file, sep=None, engine="python")

    lower_cols = {}
    for c in df.columns:
        key = c.replace("\ufeff", "").strip().lower()
        lower_cols[key] = c

    obrigatorias = ["nome", "numero", "contacto", "email"]
    for col in obrigatorias:
        if col not in lower_cols:
            return 0, (
                f"Coluna '{col}' em falta. Colunas detetadas: "
                f"{', '.join(df.columns.astype(str))}"
            )

    count = 0
    for _, row in df.iterrows():
        nome = str(row[lower_cols["nome"]])
        numero = str(row[lower_cols["numero"]])
        contacto = str(row[lower_cols["contacto"]])
        email = str(row[lower_cols["email"]])
        if nome.strip() == "" or numero.strip() == "":
            continue
        adicionar_socio(nome, numero, contacto, email)
        count += 1

    return count, None

def gerar_pdf_historico(df, titulo="Histórico de Quotas"):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, height - 50, titulo)

    c.setFont("Helvetica", 10)
    y = height - 80

    for _, row in df.iterrows():
        pago_label = "Pago" if row["pago"] in (1, "Sim", "SIM") else "Em atraso"
        linha = f"{row['ano']} - {row['mes']}: {pago_label}"
        c.drawString(40, y, linha)
        y -= 16
        if y < 40:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = height - 40

    c.save()
    buffer.seek(0)
    return buffer

# =============================
#  CONFIG INICIAL
# =============================
CLUBE = get_config("nome_clube", "Gestão de Quotas Clube de Hóquei dos Carvalhos")
VALOR_QUOTA = float(get_config("valor_quota", "5"))
LOGO = get_config("logo_path", "")
LIMITE_ATRASOS = int(get_config("limite_atrasos", "3"))

st.set_page_config(page_title=CLUBE, layout="wide")

# =============================
#  ESTILO (SIMPLE, MODERNO)
# =============================
st.markdown(
    """
    <style>
    body {
        background-color: #f3f4f6;
    }
    .main-header {
        background: #ffffff;
        padding: 16px 24px;
        border-radius: 16px;
        box-shadow: 0 8px 16px rgba(15,23,42,0.06);
        margin-bottom: 16px;
        border: 1px solid #e5e7eb;
    }
    .main-title {
        font-size: 1.8rem;
        font-weight: 800;
        color: #111827;
        margin-bottom: 2px;
    }
    .main-subtitle {
        font-size: 0.9rem;
        color: #6b7280;
    }
    .card {
        background: #ffffff;
        padding: 16px 20px;
        border-radius: 16px;
        box-shadow: 0 6px 14px rgba(15,23,42,0.05);
        border: 1px solid #e5e7eb;
        margin-bottom: 16px;
    }
    .stat-label {
        font-size: 0.75rem;
        text-transform: uppercase;
        letter-spacing: .08em;
        color: #6b7280;
    }
    .stat-value {
        font-size: 1.6rem;
        font-weight: 700;
        color: #111827;
    }
    .months-box {
        background: #eef2ff;
        border-radius: 16px;
        padding: 14px 16px;
        border: 1px solid #c7d2fe;
        margin-top: 8px;
    }
    .months-header-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 8px;
    }
    .months-title {
        font-weight: 600;
        color: #111827;
        font-size: 0.95rem;
        display: flex;
        gap: 6px;
        align-items: center;
    }
    .months-badge {
        padding: 4px 10px;
        border-radius: 999px;
        background: #fee2e2;
        color: #b91c1c;
        font-size: 0.78rem;
        font-weight: 600;
    }
    .month-card {
        text-align: center;
        padding: 8px 6px;
        margin-bottom: 6px;
        border-radius: 12px;
        border: 1px solid transparent;
        font-size: 0.84rem;
    }
    .month-label {
        font-size: 0.8rem;
        margin-top: 2px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# =============================
#  HEADER + NAV (TABS EM CIMA)
# =============================
with st.container():
    st.markdown('<div class="main-header">', unsafe_allow_html=True)
    cols = st.columns([1, 5])
    with cols[0]:
        if LOGO and os.path.exists(LOGO):
            st.image(LOGO, width=70)
    with cols[1]:
        st.markdown(f"<div class='main-title'>🏒 {CLUBE}</div>", unsafe_allow_html=True)
        st.markdown(
            "<div class='main-subtitle'>Plataforma de gestão de sócios e quotas</div>",
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)

tabs = st.tabs(["Dashboard", "Sócios", "Quotas", "Histórico", "Configurações"])

atualizar_status(LIMITE_ATRASOS)

# =============================
#  DASHBOARD
# =============================
with tabs[0]:
    socios = listar_socios()
    total = len(socios)
    ativos = len(socios[socios["ativo"] == 1])

    cursor.execute("SELECT COUNT(*) FROM quotas WHERE pago=0")
    atraso_total = cursor.fetchone()[0]

    c1, c2, c3 = st.columns(3)
    for col, label, value in [
        (c1, "Sócios Totais", total),
        (c2, "Sócios Ativos", ativos),
        (c3, "Quotas em Atraso", atraso_total),
    ]:
        with col:
            st.markdown(
                f"""
                <div class="card">
                    <div class="stat-label">{label}</div>
                    <div class="stat-value">{value}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

# =============================
#  SÓCIOS
# =============================
with tabs[1]:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### Lista de Sócios")

    socios = listar_socios()
    if len(socios) > 0:
        socios["estado"] = socios["ativo"].apply(
            lambda x: "ATIVO" if x == 1 else "INATIVO"
        )
        st.dataframe(
            socios[["id", "nome", "numero", "contacto", "email", "estado"]],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Ainda não existem sócios registados.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### Importar Sócios de CSV")
    csv_file = st.file_uploader(
        "Ficheiro CSV com sócios (exportado do Excel)", type=["csv"], key="csv_socios"
    )
    if csv_file is not None:
        if st.button("Importar Sócios do CSV"):
            try:
                qtd, erro = importar_socios_de_csv(csv_file)
                if erro:
                    st.error(erro)
                else:
                    st.success(f"Foram importados {qtd} sócios do ficheiro.")
            except Exception as e:
                st.error(f"Ocorreu um erro ao ler o CSV: {e}")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### Eliminar Sócio")
    socios = listar_socios()
    if len(socios) > 0:
        opcoes = {f'{row["id"]} - {row["nome"]}': row["id"] for _, row in socios.iterrows()}
        escolha = st.selectbox("Escolher sócio para eliminar", list(opcoes.keys()))
        if st.button("Eliminar sócio selecionado"):
            apagar_socio(opcoes[escolha])
            st.error("Sócio eliminado (com histórico).")
    else:
        st.write("Sem sócios para eliminar.")

    if st.button("❗ Eliminar TODOS os sócios"):
        apagar_todos_socios()
        st.error("Todos os sócios foram removidos!")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### Adicionar Sócio manualmente")

    nome = st.text_input("Nome")
    numero = st.text_input("Número")
    contacto = st.text_input("Contacto")
    email = st.text_input("Email")

    if st.button("Guardar Sócio"):
        if nome.strip() == "" or numero.strip() == "":
            st.warning("Nome e número são obrigatórios.")
        else:
            adicionar_socio(nome, numero, contacto, email)
            st.success("Sócio adicionado.")
    st.markdown("</div>", unsafe_allow_html=True)

# =============================
#  QUOTAS – GRELLHA DE MESES
# =============================
with tabs[2]:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### Registar / Gerir Quotas")

    socios = listar_socios()
    if len(socios) == 0:
        st.warning("Não existem sócios.")
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        socio_nome = st.selectbox("Sócio", socios["nome"].tolist())
        socio_id = int(socios[socios["nome"] == socio_nome]["id"].values[0])
        ano = st.number_input("Ano", 2020, 2050, datetime.now().year)

        meses = [
            "Janeiro","Fevereiro","Março","Abril","Maio","Junho",
            "Julho","Agosto","Setembro","Outubro","Novembro","Dezembro"
        ]

        estado_meses = {m: 0 for m in meses}
        cursor.execute(
            "SELECT mes, pago FROM quotas WHERE socio_id=? AND ano=?",
            (socio_id, int(ano))
        )
        for mes_db, pago_db in cursor.fetchall():
            if mes_db in estado_meses:
                estado_meses[mes_db] = pago_db

        atrasos = sum(1 for v in estado_meses.values() if v == 0)

        st.markdown(
            f"""
            <div class="months-box">
              <div class="months-header-row">
                <div class="months-title">📅 Meses do Ano</div>
                <div class="months-badge">{atrasos} meses em atraso</div>
              </div>
            """,
            unsafe_allow_html=True,
        )

        rows = [st.columns(4) for _ in range(3)]

        for i, mes in enumerate(meses):
            row_idx = i // 4
            col = rows[row_idx][i % 4]
            pago = estado_meses.get(mes, 0)

            bg = "#e0fbea" if pago else "#fee2e2"
            color = "#047857" if pago else "#b91c1c"
            label = "Pago" if pago else "Em atraso"

            col.markdown(
                f"""
                <div class="month-card" style="background:{bg}; border-color:{color}33;">
                    <div style="font-weight:600; color:{color};">{mes}</div>
                    <div class="month-label" style="color:{color};">{label}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if col.button("Alterar", key=f"btn_{socio_id}_{ano}_{mes}"):
                cursor.execute(
                    "SELECT id, pago FROM quotas WHERE socio_id=? AND ano=? AND mes=?",
                    (socio_id, int(ano), mes)
                )
                row_db = cursor.fetchone()
                if row_db:
                    novo = 0 if row_db[1] == 1 else 1
                    cursor.execute(
                        "UPDATE quotas SET pago=? WHERE id=?",
                        (novo, row_db[0])
                    )
                else:
                    cursor.execute(
                        "INSERT INTO quotas (socio_id, mes, ano, pago) VALUES (?,?,?,1)",
                        (socio_id, mes, int(ano))
                    )
                conn.commit()
                st.rerun()

        st.markdown("</div>", unsafe_allow_html=True)  # months-box
        st.markdown("</div>", unsafe_allow_html=True)  # card

    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### Quotas Registadas")
    tabela = pd.read_sql_query("""
        SELECT quotas.id,
               socios.nome,
               quotas.mes,
               quotas.ano,
               quotas.pago
        FROM quotas
        JOIN socios ON socios.id = quotas.socio_id
        ORDER BY quotas.ano DESC, quotas.id DESC
    """, conn)

    if len(tabela) == 0:
        st.info("Sem quotas registadas.")
    else:
        tabela["pago"] = tabela["pago"].apply(lambda x: "Sim" if x == 1 else "Não")
        st.dataframe(tabela, use_container_width=True, hide_index=True)
    st.markdown("</div>", unsafe_allow_html=True)

# =============================
#  HISTÓRICO + PDF
# =============================
with tabs[3]:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### Histórico do Sócio")

    pesquisa = st.text_input("Nome ou Número do Sócio")

    if pesquisa:
        df = pd.read_sql_query("""
            SELECT socios.nome,
                   socios.numero,
                   quotas.mes,
                   quotas.ano,
                   quotas.pago
            FROM socios
            LEFT JOIN quotas ON quotas.socio_id = socios.id
            WHERE socios.nome LIKE ? OR socios.numero LIKE ?
            ORDER BY quotas.ano DESC, quotas.mes DESC
        """, conn, params=(f"%{pesquisa}%", f"%{pesquisa}%"))

        if len(df) == 0:
            st.warning("Nenhum sócio encontrado.")
        else:
            df_mostrar = df.copy()
            df_mostrar["pago"] = df_mostrar["pago"].apply(
                lambda x: "Sim" if x == 1 else "Não"
            )
            st.dataframe(df_mostrar, use_container_width=True, hide_index=True)

            pdf_bytes = gerar_pdf_historico(df, titulo=f"Histórico de Quotas - {pesquisa}")
            st.download_button(
                "📄 Exportar histórico para PDF",
                data=pdf_bytes,
                file_name=f"historico_{pesquisa}.pdf",
                mime="application/pdf"
            )
    else:
        st.info("Escreve o nome ou número do sócio para ver o histórico.")
    st.markdown("</div>", unsafe_allow_html=True)

# =============================
#  CONFIGURAÇÕES
# =============================
with tabs[4]:
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### Configurações do Clube")

    novo_nome = st.text_input("Nome do Clube", CLUBE)
    novo_valor = st.number_input("Valor Mensal da Quota (€)", 0.0, 100.0, VALOR_QUOTA)

    limite_atrasos_atual = int(get_config("limite_atrasos", str(LIMITE_ATRASOS)))
    novo_limite = st.number_input(
        "Quotas em atraso para ficar INATIVO",
        min_value=1,
        max_value=36,
        value=limite_atrasos_atual
    )

    logo_file = st.file_uploader("Carregar Logótipo", type=["png", "jpg", "jpeg"])

    if st.button("Guardar Configurações"):
        set_config("nome_clube", novo_nome)
        set_config("valor_quota", str(novo_valor))
        set_config("limite_atrasos", str(novo_limite))

        if logo_file:
            path = "logo_clube.png"
            with open(path, "wb") as f:
                f.write(logo_file.getbuffer())
            set_config("logo_path", path)

        atualizar_status(novo_limite)
        st.success("Configurações guardadas! Recarrega a página.")
    st.markdown("</div>", unsafe_allow_html=True)
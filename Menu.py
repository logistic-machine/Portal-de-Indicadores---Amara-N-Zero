import streamlit as st
from ui import aplicar_estilo_amara

st.set_page_config(
    page_title="Portal de Indicadores Logísticos - Amara NZero Brasil",
    page_icon="🟢",
    layout="wide"
)

# Aplica o padrão visual corporativo
aplicar_estilo_amara("Monitoramento Logístico Integrado - Visão Geral")

st.info("👈 **Utilize o menu lateral esquerdo** para navegar entre os módulos de indicadores:")

st.markdown("""
### 🚀 Bem-vindo ao Portal de Indicadores
Este portal integra em tempo real as bases de dados do SQL Server, arquivos locais e extrações do SAP para dar suporte à operação logística da **Amara NZero Brasil**.

""")
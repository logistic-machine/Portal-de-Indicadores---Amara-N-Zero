import pandas as pd
from sqlalchemy import create_engine, text
import urllib

server = '10.10.11.1,2433'
database = 'WMS_STANDARD_BOX'

# Usando Autenticação Integrada do Windows (Trusted Connection)
params = urllib.parse.quote_plus(
    f"DRIVER={{SQL Server}};"
    f"SERVER={server};"
    f"DATABASE={database};"
    f"Trusted_Connection=yes;"
)

connection_string = f"mssql+pyodbc:///?odbc_connect={params}"

try:
    print("Tentando conectar ao Servidor SQL Server com Autenticação do Windows...")
    engine = create_engine(connection_string)
    
    with engine.connect() as connection:
        resultado = connection.execute(text("SELECT @@VERSION AS VersaoSQL"))
        versao = resultado.fetchone()[0]
        
        print("\n✅ Conexão bem-sucedida!")
        print(f"Versão do SQL Server: {versao}")
        
        # Testando a leitura da sua view ou tabela

        # Substitua pelo nome real da sua tabela ou view do WMS
        query_teste = text("SELECT TOP 5 * FROM [dbo].VIW_GCS_ENTRADA_TEMPO_TAREFA")   
        
        df = pd.read_sql(query_teste, con=engine)
        
        print(f"\n📦 Dados carregados com sucesso! Linhas obtidas: {len(df)}")
        print(df.head(2))

except Exception as e:
    print("\n❌ Falha ao conectar:")
    print(e)
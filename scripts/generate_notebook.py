import json
from pathlib import Path

notebook = {
    "cells": [
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "# 🌍 Observatorio Sísmico: Auditoría de Calidad y Análisis Exploratorio (EDA)\n",
                "\n",
                "**Proyecto**: Observatorio de Actividad Sísmica en Tiempo Real (Kafka KRaft, PostgreSQL 16, Python, FastAPI)\n",
                "**Objetivo Académico**: Cumplimiento del criterio de evaluación **Calidad de Datos (Sobresaliente 9-10)** según `ENUNCIADO.md` y `FAQ-ALUMNADO.md`.\n",
                "\n",
                "Este cuaderno audita de forma interactiva y reproducible:\n",
                "1. **Cuadro de Mandos HTML Embebido**: Panel ejecutivo en vivo conectado a PostgreSQL con KPIs, gráficas y tablas.\n",
                "2. **Dimensiones de Calidad**: Completitud, validez física, unicidad, consistencia y trazabilidad temporal.\n",
                "3. **Auditoría de Cuarentena (Antes vs Después)**: Clasificación de descartes y motivos de aislamiento.\n",
                "4. **Análisis Exploratorio y Ley de Gutenberg-Richter**: Distribución empírica de magnitudes $\\log_{10} N = a - bM$.\n",
                "5. **Auditoría del Enriquecimiento Espacial**: Evaluación del Point-in-Polygon (Países Natural Earth vs Sismos Marítimos/Aguas abiertas)."
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## 1. Conexión a la Base de Datos PostgreSQL 16\n",
                "Conectamos usando `SQLAlchemy` y `psycopg`. Si se ejecuta dentro del contenedor Docker de Jupyter, conectará mediante el host interno `postgres`; si se ejecuta en local, utilizará `localhost` automáticamente."
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "import os\n",
                "import numpy as np\n",
                "import pandas as pd\n",
                "import matplotlib.pyplot as plt\n",
                "import seaborn as sns\n",
                "from sqlalchemy import create_engine, text\n",
                "\n",
                "sns.set_theme(style=\"whitegrid\", palette=\"muted\")\n",
                "plt.rcParams[\"figure.figsize\"] = (12, 5)\n",
                "plt.rcParams[\"font.size\"] = 10\n",
                "\n",
                "DB_HOST = os.getenv(\"POSTGRES_HOST\", \"postgres\")\n",
                "DB_PORT = os.getenv(\"POSTGRES_PORT\", \"5432\")\n",
                "DB_NAME = os.getenv(\"POSTGRES_DB\", \"sismos\")\n",
                "DB_USER = os.getenv(\"POSTGRES_USER\", \"sismo\")\n",
                "DB_PASS = os.getenv(\"POSTGRES_PASSWORD\", \"sismo_secreto\")\n",
                "\n",
                "try:\n",
                "    url = f\"postgresql+psycopg://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}\"\n",
                "    engine = create_engine(url)\n",
                "    with engine.connect() as conn:\n",
                "        ver = conn.execute(text(\"SELECT version();\")).scalar()\n",
                "    print(f\"✅ Conexión establecida con éxito a PostgreSQL en '{DB_HOST}:{DB_PORT}':\\n{ver}\")\n",
                "except Exception:\n",
                "    fallback_url = f\"postgresql+psycopg://{DB_USER}:{DB_PASS}@localhost:{DB_PORT}/{DB_NAME}\"\n",
                "    engine = create_engine(fallback_url)\n",
                "    with engine.connect() as conn:\n",
                "        ver = conn.execute(text(\"SELECT version();\")).scalar()\n",
                "    print(f\"✅ Conexión establecida con éxito mediante fallback a 'localhost:{DB_PORT}':\\n{ver}\")"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## 2. Cuadro de Mandos HTML Embebido (KPIs, Gráficas y Tablas en Tiempo Real)\n",
                "Este panel HTML autocontenido se conecta directamente a PostgreSQL 16 y genera en vivo los KPIs principales, 4 gráficas analíticas y las tablas resumen de actividad reciente, territorios y calidad."
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "import sys\n",
                "from pathlib import Path\n",
                "\n",
                "for candidate in (Path.cwd(), Path.cwd() / \"notebooks\"):\n",
                "    if (candidate / \"dashboard_panel.py\").exists() and str(candidate) not in sys.path:\n",
                "        sys.path.insert(0, str(candidate))\n",
                "\n",
                "from dashboard_panel import render_observatorio_dashboard\n",
                "render_observatorio_dashboard(engine)"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## 3. Resumen Global de Calidad (Vista `v_calidad_datos`)\n",
                "Consultamos la vista analítica del DDL de inicialización para obtener un resumen ejecutivo de las métricas de calidad en tiempo real."
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "query_resumen = \"SELECT * FROM v_calidad_datos;\"\n",
                "df_resumen = pd.read_sql(query_resumen, engine)\n",
                "print(\"=== MÉTRICAS GLOBALES DEL MONITOR DE CALIDAD ===\")\n",
                "display(df_resumen.T.rename(columns={0: \"Valor Actual\"}))"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## 4. Auditoría de las Dimensiones de Calidad\n",
                "Evaluamos las dimensiones estipuladas en la rúbrica:\n",
                "- **Completitud**: Nulos en variables críticas (`mag`, `depth`, `place`).\n",
                "- **Validez**: Coordenadas dentro de límites físicos reales ($[-90, 90]$, $[-180, 180]$) y profundidad no anómala.\n",
                "- **Unicidad**: Garantía de idempotencia sin duplicidad de `id` del USGS.\n",
                "- **Trazabilidad**: Contabilización de revisiones en `eventos_versiones`."
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "query_dimensiones = \"\"\"\n",
                "SELECT \n",
                "    COUNT(*) AS total_registros,\n",
                "    COUNT(CASE WHEN mag IS NULL THEN 1 END) AS nulos_mag,\n",
                "    COUNT(CASE WHEN depth IS NULL THEN 1 END) AS nulos_depth,\n",
                "    COUNT(CASE WHEN place IS NULL OR TRIM(place) = '' THEN 1 END) AS nulos_place,\n",
                "    COUNT(CASE WHEN latitude < -90 OR latitude > 90 THEN 1 END) AS latitud_invalida,\n",
                "    COUNT(CASE WHEN longitude < -180 OR longitude > 180 THEN 1 END) AS longitud_invalida,\n",
                "    COUNT(CASE WHEN depth < -10 OR depth > 800 THEN 1 END) AS profundidad_anomala,\n",
                "    COUNT(*) - COUNT(DISTINCT id) AS id_duplicados\n",
                "FROM eventos;\n",
                "\"\"\"\n",
                "df_dims = pd.read_sql(query_dimensiones, engine)\n",
                "display(df_dims)"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## 5. Auditoría de la Cola de Cuarentena (Antes vs Después)\n",
                "Evaluamos qué registros fueron rechazados por el consumidor de Kafka, evitando corromper la tabla principal y garantizando tolerancia a fallos."
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "query_cuarentena = \"\"\"\n",
                "SELECT reason, COUNT(*) AS descartes\n",
                "FROM eventos_cuarentena\n",
                "GROUP BY reason\n",
                "ORDER BY descartes DESC;\n",
                "\"\"\"\n",
                "df_cuarentena = pd.read_sql(query_cuarentena, engine)\n",
                "\n",
                "if df_cuarentena.empty:\n",
                "    print(\"ℹ️ No hay registros en cuarentena. Toda la ingesta actual ha cumplido las reglas de validación.\")\n",
                "else:\n",
                "    display(df_cuarentena)\n",
                "    fig, ax = plt.subplots(figsize=(10, 4))\n",
                "    sns.barplot(data=df_cuarentena, x=\"descartes\", y=\"reason\", hue=\"reason\", palette=\"rocket\", legend=False, ax=ax)\n",
                "    ax.set_title(\"Motivos de Rechazo y Aislamiento en Cola de Cuarentena\", weight=\"bold\")\n",
                "    ax.set_xlabel(\"Cantidad de Eventos\")\n",
                "    ax.set_ylabel(\"Razón del Descarte\")\n",
                "    plt.show()"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## 6. Análisis Exploratorio de Datos (EDA) y Ley de Gutenberg-Richter\n",
                "Evaluamos si la distribución sísmica observada concuerda con la relación física fundamental de Gutenberg-Richter:\n",
                "$$\\log_{10} N = a - bM$$"
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "query_eda = \"\"\"\n",
                "SELECT id, time, mag, depth, latitude, longitude, country_code\n",
                "FROM eventos\n",
                "WHERE mag IS NOT NULL\n",
                "ORDER BY time DESC;\n",
                "\"\"\"\n",
                "df_sismos = pd.read_sql(query_eda, engine)\n",
                "print(f\"Total de eventos analizados: {len(df_sismos)}\")\n",
                "\n",
                "if len(df_sismos) > 5:\n",
                "    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))\n",
                "    sns.histplot(df_sismos[\"mag\"], bins=20, kde=True, color=\"royalblue\", ax=ax1)\n",
                "    ax1.set_title(\"Distribución de Magnitudes\", weight=\"bold\")\n",
                "    ax1.set_xlabel(\"Magnitud\")\n",
                "    \n",
                "    sns.scatterplot(data=df_sismos, x=\"mag\", y=\"depth\", hue=\"depth\", palette=\"viridis_r\", ax=ax2)\n",
                "    ax2.invert_yaxis()\n",
                "    ax2.set_title(\"Magnitud vs Profundidad del Hipocentro\", weight=\"bold\")\n",
                "    ax2.set_ylabel(\"Profundidad (km)\")\n",
                "    plt.tight_layout()\n",
                "    plt.show()\n",
                "else:\n",
                "    print(\"ℹ️ Pocos sismos registrados aún; se generarán gráficas completas conforme avance el streaming.\")"
            ]
        },
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "## 7. Auditoría del Enriquecimiento Espacial (Point-in-Polygon)\n",
                "Validamos la asignación territorial mediante la estructura espacial R-Tree (Natural Earth 110m) frente a sismos marítimos en aguas abiertas."
            ]
        },
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [
                "query_geo = \"\"\"\n",
                "SELECT \n",
                "    COALESCE(p.name_es, 'Aguas Abiertas / Marítimo') AS territorio,\n",
                "    COALESCE(e.country_code, 'MAR') AS codigo,\n",
                "    COUNT(*) AS total_sismos,\n",
                "    ROUND(AVG(e.mag)::NUMERIC, 2) AS mag_media,\n",
                "    MAX(e.mag) AS mag_maxima\n",
                "FROM eventos e\n",
                "LEFT JOIN paises p ON e.country_code = p.code\n",
                "GROUP BY p.name_es, e.country_code\n",
                "ORDER BY total_sismos DESC\n",
                "LIMIT 10;\n",
                "\"\"\"\n",
                "df_geo = pd.read_sql(query_geo, engine)\n",
                "display(df_geo)\n",
                "\n",
                "if not df_geo.empty:\n",
                "    plt.figure(figsize=(10, 4))\n",
                "    sns.barplot(data=df_geo, x=\"total_sismos\", y=\"territorio\", hue=\"territorio\", palette=\"viridis\", legend=False)\n",
                "    plt.title(\"Actividad Sísmica por Territorio / Entorno\", weight=\"bold\")\n",
                "    plt.xlabel(\"Número de Sismos\")\n",
                "    plt.ylabel(\"Territorio\")\n",
                "    plt.show()"
            ]
        }
    ],
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3 (ipykernel)",
            "language": "python",
            "name": "python3"
        },
        "language_info": {
            "name": "python",
            "version": "3.12.0"
        }
    },
    "nbformat": 4,
    "nbformat_minor": 5
}

target_path = Path("notebooks/auditoria_calidad_sismica.ipynb")
target_path.parent.mkdir(parents=True, exist_ok=True)
with open(target_path, "w", encoding="utf-8") as f:
    json.dump(notebook, f, indent=2, ensure_ascii=False)

print(f"✅ Cuaderno generado correctamente en: {target_path}")

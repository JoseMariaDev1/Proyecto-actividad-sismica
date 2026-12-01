"""Generador de cuadro de mandos HTML embebido para Jupyter Lab.

Se conecta a PostgreSQL 16 mediante SQLAlchemy, consulta las métricas en vivo
del Observatorio Sísmico y construye un panel HTML autocontenido con KPIs,
gráficas Matplotlib embebidas en base64 y tablas resumen estilizadas.
"""

from __future__ import annotations

import base64
import html
import io
from datetime import datetime, timezone
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import HTML, display
from sqlalchemy.engine import Engine


def _fig_to_base64(fig: plt.Figure) -> str:
    """Convierte una figura Matplotlib en una cadena PNG codificada en base64."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    buf.seek(0)
    return base64.b64encode(buf.read()).decode("ascii")


def _mag_badge(mag: Any) -> str:
    """Devuelve un badge HTML coloreado según la severidad de la magnitud."""
    if pd.isna(mag):
        return '<span class="obs-badge obs-badge-muted">ND</span>'
    val = float(mag)
    if val >= 6.0:
        cls = "obs-badge-critical"
    elif val >= 4.5:
        cls = "obs-badge-high"
    elif val >= 2.5:
        cls = "obs-badge-med"
    else:
        cls = "obs-badge-low"
    return f'<span class="obs-badge {cls}">{val:.2f}</span>'


def _build_temporal_chart(df_trend: pd.DataFrame) -> str:
    """Genera la gráfica de evolución horaria de eventos y magnitud máxima."""
    fig, ax1 = plt.subplots(figsize=(6.4, 3.2), facecolor="#ffffff")
    ax1.set_facecolor("#f8fafc")

    if df_trend.empty:
        ax1.text(0.5, 0.5, "Sin datos temporales suficientes", ha="center", va="center", color="#64748b")
        ax1.set_axis_off()
        return _fig_to_base64(fig)

    horas = pd.to_datetime(df_trend["hora"])
    x = np.arange(len(horas))
    labels = [h.strftime("%d/%m %Hh") for h in horas]

    ax1.bar(x, df_trend["total"], color="#3b82f6", alpha=0.82, width=0.68, label="Eventos / hora")
    ax1.set_ylabel("Nº Sismos", color="#1d4ed8", fontsize=9, fontweight="bold")
    ax1.tick_params(axis="y", labelcolor="#1d4ed8", labelsize=8)
    ax1.grid(axis="y", linestyle="--", alpha=0.45)

    step = max(1, len(x) // 7)
    ax1.set_xticks(x[::step])
    ax1.set_xticklabels(labels[::step], rotation=25, ha="right", fontsize=8, color="#475569")

    if df_trend["max_mag"].notna().any():
        ax2 = ax1.twinx()
        ax2.plot(x, df_trend["max_mag"], color="#ef4444", marker="o", markersize=3.5, linewidth=1.8, label="Mag. máx")
        ax2.set_ylabel("Mag. Máxima", color="#dc2626", fontsize=9, fontweight="bold")
        ax2.tick_params(axis="y", labelcolor="#dc2626", labelsize=8)

    ax1.set_title("Actividad Sísmica Reciente (Ventanas de 1h UTC)", fontsize=10.5, fontweight="bold", color="#0f172a", pad=10)
    fig.tight_layout()
    return _fig_to_base64(fig)


def _build_territories_chart(df_geo: pd.DataFrame) -> str:
    """Genera el gráfico horizontal del Top 10 de territorios sísmicos."""
    fig, ax = plt.subplots(figsize=(6.4, 3.2), facecolor="#ffffff")
    ax.set_facecolor("#f8fafc")

    if df_geo.empty:
        ax.text(0.5, 0.5, "Sin datos geográficos", ha="center", va="center", color="#64748b")
        ax.set_axis_off()
        return _fig_to_base64(fig)

    df_plot = df_geo.sort_values("total_sismos", ascending=True)
    colors = ["#0ea5e9" if code == "MAR" else "#10b981" for code in df_plot["codigo"]]
    bars = ax.barh(df_plot["territorio"], df_plot["total_sismos"], color=colors, height=0.68)

    ax.set_title("Top 10 Territorios / Entorno (Azul = Marítimo)", fontsize=10.5, fontweight="bold", color="#0f172a", pad=10)
    ax.set_xlabel("Cantidad de Sismos", fontsize=9, color="#334155")
    ax.tick_params(axis="both", labelsize=8, colors="#334155")
    ax.grid(axis="x", linestyle="--", alpha=0.45)

    max_val = df_plot["total_sismos"].max()
    for bar in bars:
        width = bar.get_width()
        ax.text(width + max_val * 0.015, bar.get_y() + bar.get_height() / 2, f"{int(width)}",
                va="center", ha="left", fontsize=8, color="#0f172a", fontweight="bold")
    ax.set_xlim(0, max_val * 1.14)

    fig.tight_layout()
    return _fig_to_base64(fig)


def _build_gutenberg_chart(df_mags: pd.DataFrame) -> str:
    """Genera histograma de magnitudes y ajuste logarítmico Gutenberg-Richter."""
    fig, ax1 = plt.subplots(figsize=(6.4, 3.2), facecolor="#ffffff")
    ax1.set_facecolor("#f8fafc")

    mags = df_mags["mag"].dropna().to_numpy()
    if len(mags) < 5:
        ax1.text(0.5, 0.5, "Se requieren al menos 5 eventos con magnitud", ha="center", va="center", color="#64748b")
        ax1.set_axis_off()
        return _fig_to_base64(fig)

    ax1.hist(mags, bins=22, color="#6366f1", alpha=0.75, edgecolor="#ffffff", label="Frecuencia")
    ax1.set_xlabel("Magnitud (M)", fontsize=9, color="#334155")
    ax1.set_ylabel("Frecuencia", fontsize=9, color="#4338ca", fontweight="bold")
    ax1.tick_params(axis="y", labelcolor="#4338ca", labelsize=8)
    ax1.tick_params(axis="x", labelsize=8, colors="#334155")
    ax1.grid(axis="y", linestyle="--", alpha=0.45)

    # Curva acumulada log10 N(>= M) en eje secundario
    bins_m = np.linspace(max(0.0, float(np.floor(mags.min()))), float(np.ceil(mags.max())), 16)
    counts_ge = np.array([(mags >= m).sum() for m in bins_m])
    valid = counts_ge > 0
    if valid.sum() >= 3:
        ax2 = ax1.twinx()
        log_n = np.log10(counts_ge[valid])
        ax2.plot(bins_m[valid], log_n, color="#f59e0b", marker="s", markersize=3.5, linewidth=1.8, label="log10 N(>=M)")
        ax2.set_ylabel("log10 N(>= M)", fontsize=9, color="#b45309", fontweight="bold")
        ax2.tick_params(axis="y", labelcolor="#b45309", labelsize=8)

    ax1.set_title("Distribución de Magnitudes & Gutenberg-Richter", fontsize=10.5, fontweight="bold", color="#0f172a", pad=10)
    fig.tight_layout()
    return _fig_to_base64(fig)


def _build_depth_scatter_chart(df_mags: pd.DataFrame) -> str:
    """Genera dispersión Magnitud vs Profundidad focal con eje Y invertido."""
    fig, ax = plt.subplots(figsize=(6.4, 3.2), facecolor="#ffffff")
    ax.set_facecolor("#f8fafc")

    df_valid = df_mags.dropna(subset=["mag", "depth"])
    if df_valid.empty:
        ax.text(0.5, 0.5, "Sin datos de magnitud y profundidad", ha="center", va="center", color="#64748b")
        ax.set_axis_off()
        return _fig_to_base64(fig)

    sc = ax.scatter(
        df_valid["mag"],
        df_valid["depth"],
        c=df_valid["depth"],
        cmap="viridis_r",
        alpha=0.72,
        s=22,
        edgecolors="none",
    )
    tsunamis = df_valid[df_valid["tsunami"] == 1]
    if not tsunamis.empty:
        ax.scatter(
            tsunamis["mag"],
            tsunamis["depth"],
            facecolors="none",
            edgecolors="#ef4444",
            s=80,
            linewidths=1.8,
            label="Alerta Tsunami",
        )
        ax.legend(loc="lower left", fontsize=8, frameon=True)

    ax.invert_yaxis()
    ax.set_title("Magnitud vs Profundidad del Hipocentro (km)", fontsize=10.5, fontweight="bold", color="#0f172a", pad=10)
    ax.set_xlabel("Magnitud", fontsize=9, color="#334155")
    ax.set_ylabel("Profundidad (km)", fontsize=9, color="#334155")
    ax.tick_params(axis="both", labelsize=8, colors="#334155")
    ax.grid(True, linestyle="--", alpha=0.4)
    cbar = fig.colorbar(sc, ax=ax, pad=0.02)
    cbar.ax.tick_params(labelsize=7)
    cbar.set_label("km", fontsize=8)

    fig.tight_layout()
    return _fig_to_base64(fig)


def render_observatorio_dashboard(engine: Engine) -> None:
    """Consulta PostgreSQL en vivo y renderiza el cuadro de mandos HTML embebido."""
    df_calidad = pd.read_sql("SELECT * FROM v_calidad_datos;", engine)
    cal = df_calidad.iloc[0]

    df_stats = pd.read_sql(
        """
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE mode = 'live') AS total_live,
            COUNT(*) FILTER (WHERE mode = 'replay') AS total_replay,
            ROUND(AVG(mag)::NUMERIC, 2) AS mag_media,
            MAX(mag) AS mag_max,
            COUNT(*) FILTER (WHERE tsunami = 1) AS total_tsunami,
            MIN(time) AS fecha_min,
            MAX(time) AS fecha_max,
            (SELECT COUNT(*) FROM eventos_raw) AS total_raw
        FROM eventos;
        """,
        engine,
    )
    st = df_stats.iloc[0]

    df_max_ev = pd.read_sql(
        """
        SELECT place, mag, time
        FROM eventos
        WHERE mag IS NOT NULL
        ORDER BY mag DESC, time DESC
        LIMIT 1;
        """,
        engine,
    )

    df_recent = pd.read_sql(
        """
        SELECT
            e.id,
            e.time,
            e.mag,
            e.depth,
            COALESCE(e.place, 'Sin descripción') AS place,
            COALESCE(e.country_code, 'MAR') AS country_code,
            COALESCE(p.name_es, 'Aguas Abiertas') AS country_name,
            e.mode,
            e.status,
            e.tsunami
        FROM eventos e
        LEFT JOIN paises p ON e.country_code = p.code
        ORDER BY e.time DESC
        LIMIT 10;
        """,
        engine,
    )

    df_geo = pd.read_sql(
        """
        SELECT
            COALESCE(p.name_es, 'Aguas Abiertas / Marítimo') AS territorio,
            COALESCE(e.country_code, 'MAR') AS codigo,
            COUNT(*) AS total_sismos,
            ROUND(AVG(e.mag)::NUMERIC, 2) AS mag_media,
            MAX(e.mag) AS mag_maxima,
            COALESCE(SUM(e.tsunami), 0) AS alertas_tsunami
        FROM eventos e
        LEFT JOIN paises p ON e.country_code = p.code
        GROUP BY p.name_es, e.country_code
        ORDER BY total_sismos DESC
        LIMIT 10;
        """,
        engine,
    )

    df_trend = pd.read_sql(
        """
        WITH base AS (
            SELECT time, mag
            FROM eventos
            WHERE mode = 'live'
              AND time >= (SELECT MAX(time) - INTERVAL '48 hours' FROM eventos WHERE mode = 'live')
        )
        SELECT
            DATE_TRUNC('hour', time) AS hora,
            COUNT(*) AS total,
            MAX(mag) AS max_mag
        FROM base
        GROUP BY 1
        ORDER BY 1;
        """,
        engine,
    )
    if df_trend.empty:
        df_trend = pd.read_sql(
            """
            SELECT
                DATE_TRUNC('day', time) AS hora,
                COUNT(*) AS total,
                MAX(mag) AS max_mag
            FROM eventos
            GROUP BY 1
            ORDER BY 1 DESC
            LIMIT 30;
            """,
            engine,
        ).sort_values("hora")

    df_mags = pd.read_sql("SELECT mag, depth, tsunami FROM eventos WHERE mag IS NOT NULL;", engine)

    df_dims = pd.read_sql(
        """
        SELECT
            COUNT(*) AS total_registros,
            COUNT(CASE WHEN mag IS NULL THEN 1 END) AS nulos_mag,
            COUNT(CASE WHEN depth IS NULL THEN 1 END) AS nulos_depth,
            COUNT(CASE WHEN place IS NULL OR TRIM(place) = '' THEN 1 END) AS nulos_place,
            COUNT(CASE WHEN latitude < -90 OR latitude > 90 THEN 1 END) AS lat_invalida,
            COUNT(CASE WHEN longitude < -180 OR longitude > 180 THEN 1 END) AS lon_invalida,
            COUNT(*) - COUNT(DISTINCT id) AS duplicados
        FROM eventos;
        """,
        engine,
    )
    dims = df_dims.iloc[0]

    df_cuarentena = pd.read_sql(
        """
        SELECT reason, COUNT(*) AS descartes, MAX(created_at) AS ultimo_registro
        FROM eventos_cuarentena
        GROUP BY reason
        ORDER BY descartes DESC
        LIMIT 8;
        """,
        engine,
    )

    img_temporal = _build_temporal_chart(df_trend)
    img_geo = _build_territories_chart(df_geo)
    img_gutenberg = _build_gutenberg_chart(df_mags)
    img_scatter = _build_depth_scatter_chart(df_mags)

    total_ev = int(cal["total_eventos_actuales"] or 0)
    pct_pais = (int(cal["count_con_pais"] or 0) / total_ev * 100) if total_ev else 0.0
    max_place = html.escape(str(df_max_ev.iloc[0]["place"])) if not df_max_ev.empty else "—"
    mag_max_str = f"{float(st['mag_max']):.2f}" if pd.notna(st["mag_max"]) else "—"
    mag_avg_str = f"{float(st['mag_media']):.2f}" if pd.notna(st["mag_media"]) else "—"
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    recent_rows = []
    for _, r in df_recent.iterrows():
        t_str = pd.to_datetime(r["time"]).strftime("%Y-%m-%d %H:%M")
        depth_str = f"{float(r['depth']):.1f} km" if pd.notna(r["depth"]) else "ND"
        mode_cls = "obs-pill-live" if r["mode"] == "live" else "obs-pill-replay"
        tsu = "🌊 Sí" if int(r["tsunami"] or 0) == 1 else "—"
        recent_rows.append(
            f"<tr>"
            f"<td><code>{html.escape(str(r['id']))}</code></td>"
            f"<td>{t_str}</td>"
            f"<td>{html.escape(str(r['place']))}</td>"
            f"<td><span class='obs-code'>{html.escape(str(r['country_code']))}</span> {html.escape(str(r['country_name']))}</td>"
            f"<td>{_mag_badge(r['mag'])}</td>"
            f"<td>{depth_str}</td>"
            f"<td><span class='obs-pill {mode_cls}'>{html.escape(str(r['mode']))}</span></td>"
            f"<td>{tsu}</td>"
            f"</tr>"
        )
    recent_rows_html = "\n".join(recent_rows) if recent_rows else '<tr><td colspan="8" class="obs-empty">Sin eventos registrados</td></tr>'

    geo_rows = []
    for _, r in df_geo.iterrows():
        mag_m = f"{float(r['mag_media']):.2f}" if pd.notna(r["mag_media"]) else "—"
        mag_x = f"{float(r['mag_maxima']):.2f}" if pd.notna(r["mag_maxima"]) else "—"
        geo_rows.append(
            f"<tr>"
            f"<td><span class='obs-code'>{html.escape(str(r['codigo']))}</span></td>"
            f"<td><strong>{html.escape(str(r['territorio']))}</strong></td>"
            f"<td class='obs-num'>{int(r['total_sismos']):,}</td>"
            f"<td class='obs-num'>{mag_m}</td>"
            f"<td class='obs-num'>{mag_x}</td>"
            f"<td class='obs-num'>{int(r['alertas_tsunami'])}</td>"
            f"</tr>"
        )
    geo_rows_html = "\n".join(geo_rows) if geo_rows else '<tr><td colspan="6" class="obs-empty">Sin datos territoriales</td></tr>'

    quarantine_rows = []
    for _, r in df_cuarentena.iterrows():
        u_str = pd.to_datetime(r["ultimo_registro"]).strftime("%Y-%m-%d %H:%M")
        quarantine_rows.append(
            f"<tr>"
            f"<td>{html.escape(str(r['reason']))}</td>"
            f"<td class='obs-num'><strong>{int(r['descartes'])}</strong></td>"
            f"<td>{u_str}</td>"
            f"</tr>"
        )
    quarantine_html = (
        "\n".join(quarantine_rows)
        if quarantine_rows
        else '<tr><td colspan="3" class="obs-empty">Sin rechazos en cuarentena (100% válidos)</td></tr>'
    )

    html_content = f"""
<style>
  .obs-dash {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: #f1f5f9;
    color: #0f172a;
    padding: 20px;
    border-radius: 14px;
    border: 1px solid #cbd5e1;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.06);
  }}
  .obs-header {{
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
    color: #f8fafc;
    padding: 18px 22px;
    border-radius: 10px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    margin-bottom: 18px;
  }}
  .obs-header h2 {{
    margin: 0;
    font-size: 1.35rem;
    font-weight: 700;
    color: #ffffff;
  }}
  .obs-header p {{
    margin: 4px 0 0;
    font-size: 0.85rem;
    color: #cbd5e1;
  }}
  .obs-status {{
    background: rgba(16, 185, 129, 0.16);
    border: 1px solid #10b981;
    color: #6ee7b7;
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
  }}
  .obs-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }}
  .obs-kpi {{
    background: #ffffff;
    border-radius: 10px;
    padding: 14px 16px;
    border: 1px solid #e2e8f0;
    border-top: 4px solid #3b82f6;
    box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
  }}
  .obs-kpi.green {{ border-top-color: #10b981; }}
  .obs-kpi.red {{ border-top-color: #ef4444; }}
  .obs-kpi.amber {{ border-top-color: #f59e0b; }}
  .obs-kpi.indigo {{ border-top-color: #6366f1; }}
  .obs-kpi.cyan {{ border-top-color: #06b6d4; }}
  .obs-kpi-label {{
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: #64748b;
    font-weight: 700;
  }}
  .obs-kpi-val {{
    font-size: 1.65rem;
    font-weight: 800;
    color: #0f172a;
    margin: 4px 0;
    line-height: 1.1;
  }}
  .obs-kpi-sub {{
    font-size: 0.76rem;
    color: #475569;
  }}
  .obs-chart-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
    gap: 14px;
    margin-bottom: 18px;
  }}
  .obs-card {{
    background: #ffffff;
    border-radius: 10px;
    padding: 14px 16px;
    border: 1px solid #e2e8f0;
    box-shadow: 0 1px 4px rgba(15, 23, 42, 0.04);
    overflow-x: auto;
  }}
  .obs-card img {{
    width: 100%;
    height: auto;
    display: block;
    border-radius: 6px;
  }}
  .obs-card h3 {{
    margin: 0 0 10px;
    font-size: 1rem;
    font-weight: 700;
    color: #0f172a;
    border-bottom: 1px solid #e2e8f0;
    padding-bottom: 6px;
  }}
  .obs-split-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
    gap: 14px;
    margin-bottom: 14px;
  }}
  .obs-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.82rem;
  }}
  .obs-table th {{
    background: #f8fafc;
    color: #475569;
    text-align: left;
    padding: 8px 10px;
    border-bottom: 2px solid #cbd5e1;
    font-weight: 700;
    white-space: nowrap;
  }}
  .obs-table td {{
    padding: 7px 10px;
    border-bottom: 1px solid #f1f5f9;
    color: #1e293b;
    vertical-align: middle;
  }}
  .obs-table tr:hover td {{
    background: #f8fafc;
  }}
  .obs-num {{ text-align: right !important; font-variant-numeric: tabular-nums; }}
  .obs-empty {{ text-align: center; color: #64748b; padding: 14px !important; }}
  .obs-code {{
    display: inline-block;
    background: #e2e8f0;
    color: #0f172a;
    font-weight: 700;
    font-size: 0.72rem;
    padding: 2px 6px;
    border-radius: 4px;
    font-family: monospace;
  }}
  .obs-badge {{
    display: inline-block;
    padding: 2px 7px;
    border-radius: 999px;
    font-weight: 700;
    font-size: 0.75rem;
    color: #ffffff;
  }}
  .obs-badge-low {{ background: #10b981; }}
  .obs-badge-med {{ background: #f59e0b; }}
  .obs-badge-high {{ background: #f97316; }}
  .obs-badge-critical {{ background: #dc2626; }}
  .obs-badge-muted {{ background: #94a3b8; }}
  .obs-pill {{
    display: inline-block;
    padding: 2px 7px;
    border-radius: 6px;
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
  }}
  .obs-pill-live {{ background: #dcfce7; color: #166534; }}
  .obs-pill-replay {{ background: #e0e7ff; color: #3730a3; }}
  .obs-dim-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 8px;
    margin-bottom: 12px;
  }}
  .obs-dim-item {{
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 0.78rem;
  }}
  .obs-dim-item strong {{
    display: block;
    font-size: 1.05rem;
    color: #0f172a;
    margin-top: 2px;
  }}
</style>

<div class="obs-dash">
  <div class="obs-header">
    <div>
      <h2>🌍 Observatorio Sísmico — Cuadro de Mandos en Vivo</h2>
      <p>Conectado a PostgreSQL 16 (<code>{html.escape(str(engine.url.host or 'postgres'))}:{html.escape(str(engine.url.port or 5432))}/{html.escape(str(engine.url.database or 'sismos'))}</code>) · Actualizado: {now_utc}</p>
    </div>
    <div class="obs-status">● Pipeline Activo · Streaming &amp; Calidad</div>
  </div>

  <div class="obs-kpi-grid">
    <div class="obs-kpi">
      <div class="obs-kpi-label">Total Terremotos</div>
      <div class="obs-kpi-val">{total_ev:,}</div>
      <div class="obs-kpi-sub">Live: {int(st['total_live']):,} · Replay: {int(st['total_replay']):,}</div>
    </div>
    <div class="obs-kpi red">
      <div class="obs-kpi-label">Magnitud Máxima / Media</div>
      <div class="obs-kpi-val">{mag_max_str} <span style="font-size:0.9rem;color:#64748b;">(avg {mag_avg_str})</span></div>
      <div class="obs-kpi-sub" title="{max_place}">Pico: {max_place[:36]}{'...' if len(max_place) > 36 else ''}</div>
    </div>
    <div class="obs-kpi green">
      <div class="obs-kpi-label">Completitud Datos</div>
      <div class="obs-kpi-val">{float(cal['pct_completitud_mag'] or 0):.2f}%</div>
      <div class="obs-kpi-sub">Mag: {float(cal['pct_completitud_mag'] or 0):.2f}% · Prof: {float(cal['pct_completitud_depth'] or 0):.2f}%</div>
    </div>
    <div class="obs-kpi cyan">
      <div class="obs-kpi-label">Cobertura Espacial</div>
      <div class="obs-kpi-val">{pct_pais:.1f}% Países</div>
      <div class="obs-kpi-sub">Tierra: {int(cal['count_con_pais']):,} · Mar: {int(cal['count_maritimos_sin_pais']):,}</div>
    </div>
    <div class="obs-kpi indigo">
      <div class="obs-kpi-label">Trazabilidad &amp; Raw</div>
      <div class="obs-kpi-val">{int(cal['total_versiones_registradas']):,}</div>
      <div class="obs-kpi-sub">Versiones · {int(st['total_raw']):,} payloads Raw</div>
    </div>
    <div class="obs-kpi amber">
      <div class="obs-kpi-label">Cuarentena &amp; Tsunami</div>
      <div class="obs-kpi-val">{int(cal['total_descartes_cuarentena']):,} <span style="font-size:0.9rem;color:#64748b;">/ {int(st['total_tsunami'])} 🌊</span></div>
      <div class="obs-kpi-sub">Descartes aislados / Alertas tsunami</div>
    </div>
  </div>

  <div class="obs-chart-grid">
    <div class="obs-card"><img src="data:image/png;base64,{img_temporal}" alt="Actividad Temporal" /></div>
    <div class="obs-card"><img src="data:image/png;base64,{img_geo}" alt="Top Territorios" /></div>
    <div class="obs-card"><img src="data:image/png;base64,{img_gutenberg}" alt="Gutenberg-Richter" /></div>
    <div class="obs-card"><img src="data:image/png;base64,{img_scatter}" alt="Magnitud vs Profundidad" /></div>
  </div>

  <div class="obs-card" style="margin-bottom: 14px;">
    <h3>🕒 Últimos 10 Eventos Sísmicos Registrados</h3>
    <table class="obs-table">
      <thead>
        <tr>
          <th>ID Evento</th>
          <th>Fecha UTC</th>
          <th>Ubicación</th>
          <th>Territorio</th>
          <th>Mag</th>
          <th>Profundidad</th>
          <th>Modo</th>
          <th>Tsunami</th>
        </tr>
      </thead>
      <tbody>
        {recent_rows_html}
      </tbody>
    </table>
  </div>

  <div class="obs-split-grid">
    <div class="obs-card">
      <h3>🗺️ Resumen por Territorio / Entorno (Top 10)</h3>
      <table class="obs-table">
        <thead>
          <tr>
            <th>Código</th>
            <th>Territorio</th>
            <th class="obs-num">Sismos</th>
            <th class="obs-num">Mag Media</th>
            <th class="obs-num">Mag Máx</th>
            <th class="obs-num">Tsunami</th>
          </tr>
        </thead>
        <tbody>
          {geo_rows_html}
        </tbody>
      </table>
    </div>

    <div class="obs-card">
      <h3>🛡️ Auditoría de Calidad y Cola de Cuarentena</h3>
      <div class="obs-dim-grid">
        <div class="obs-dim-item">Nulos Mag<strong>{int(dims['nulos_mag'])}</strong></div>
        <div class="obs-dim-item">Nulos Profundidad<strong>{int(dims['nulos_depth'])}</strong></div>
        <div class="obs-dim-item">Coordenadas Inválidas<strong>{int(dims['lat_invalida']) + int(dims['lon_invalida'])}</strong></div>
        <div class="obs-dim-item">IDs Duplicados<strong>{int(dims['duplicados'])}</strong></div>
      </div>
      <table class="obs-table">
        <thead>
          <tr>
            <th>Motivo de Rechazo (Cuarentena)</th>
            <th class="obs-num">Descartes</th>
            <th>Último</th>
          </tr>
        </thead>
        <tbody>
          {quarantine_html}
        </tbody>
      </table>
    </div>
  </div>
</div>
"""
    display(HTML(html_content))

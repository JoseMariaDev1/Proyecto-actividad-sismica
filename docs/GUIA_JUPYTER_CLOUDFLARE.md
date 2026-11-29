# 🚀 Guía de Despliegue Seguro de Jupyter Lab (100% GRATIS)

Esta guía explica cómo acceder a **Jupyter Lab** de forma remota y segura desde cualquier lugar del mundo (ordenador portátil, tablet, móvil, red universitaria) **sin pagar absolutamente nada (0,00 €)**:
- ❌ **Sin comprar dominios** (0 €).
- ❌ **Sin registrar tarjetas de crédito**.
- ❌ **Sin abrir puertos en el router** (sin NAT ni Port Forwarding).
- ❌ **Inmune a CGNAT e IPs dinámicas** (funciona en redes móviles 4G/5G, fibra Digi, Wi-Fi de biblioteca/universidad).

---

## 1. Arquitectura 100% GRATIS: Cloudflare Quick Tunnels

Cloudflare ofrece una funcionalidad oficial y gratuita llamada **Quick Tunnels** (a través de `trycloudflare.com`):

```mermaid
flowchart LR
    subgraph WAN["🌍 Internet / Acceso Remoto"]
        User["💻 Alumno / Evaluador (Cualquier lugar)"]
    end

    subgraph CF["🛡️ Red Global de Cloudflare (0 €)"]
        Edge["Túnel Seguro HTTPS\nhttps://*.trycloudflare.com\n(Certificado SSL automático)"]
    end

    subgraph Host["🖥️ Tu Máquina / Docker Host"]
        subgraph DockerNet["Red Interna Docker (sismos-net)"]
            Tunnel["🐳 sismos-tunnel\n(cloudflared)"]
            Jupyter["🐳 sismos-jupyter\n(Puerto 8888 + JUPYTER_TOKEN)"]
            Postgres[("🐳 sismos-postgres\n(PostgreSQL 16)")]
        end
    end

    User -->|"1. Abre https://random-words.trycloudflare.com"| Edge
    Edge -->|"2. Tráfico cifrado saliente (sin puertos abiertos)"| Tunnel
    Tunnel -->|"3. Redirige internamente a http://jupyter:8888"| Jupyter
    Jupyter -->|"4. Exige Token Secreto (JUPYTER_TOKEN)"| User
    Jupyter -->|"5. Consultas SQL analíticas"| Postgres
```

### ¿Por qué es seguro si no he comprado un dominio?
1. **Tráfico 100% cifrado por HTTPS:** Cloudflare genera un subdominio aleatorio temporal (`https://xxxx-xxxx-xxxx.trycloudflare.com`) con un certificado SSL válido de Cloudflare.
2. **Protección por Token Criptográfico (`JUPYTER_TOKEN`):** Aunque alguien descubriera la URL de `trycloudflare.com`, Jupyter Lab bloquea el acceso de inmediato exigiendo el token secreto configurado en tu archivo `.env`. Nadie puede ejecutar código ni ver tus carpetas sin esa clave.
3. **Conexión Saliente (Zero Ports):** El contenedor `sismos-tunnel` se conecta desde tu casa hacia los servidores de Cloudflare mediante el puerto HTTPS 443 saliente. Tu router no tiene ningún puerto abierto al exterior.

---

## 2. Puesta en Marcha en 1 Minuto (0 Configuración Requerida)

Ya hemos dejado todo preparado en el fichero [compose.yaml](file:///c:/Users/pacol/Desktop/Proyecto%201trimestre/Proyecto-actividad-sismica/compose.yaml). No necesitas crear cuentas ni configurar DNS.

### Paso 1: Configurar tu Token Secreto en `.env`
Abre tu fichero `.env` en la raíz del proyecto y pon una contraseña robusta para Jupyter:

```dotenv
# Token secreto para entrar a Jupyter (pon la clave que tú quieras)
JUPYTER_TOKEN=mi_clave_sismica_super_segura_2026
```

### Paso 2: Arrancar los Contenedores con el Túnel Remoto
Ejecuta en tu terminal PowerShell:

```powershell
docker compose --profile remote up -d
```

*(Esto arrancará PostgreSQL, Kafka, el consumidor, el productor, las APIs, Jupyter y el túnel de Cloudflare).*

### Paso 3: Ver tu Enlace HTTPS Gratuito
Ejecuta el siguiente comando para ver los registros del túnel:

```powershell
docker compose logs sismos-tunnel
```

Verás un mensaje como este en la consola:
```text
+--------------------------------------------------------------------------------------------+
| Your quick Tunnel has been created! Visit it at (it may take some time to be reachable):  |
| https://random-words-generated-here.trycloudflare.com                                      |
+--------------------------------------------------------------------------------------------+
```

### Paso 4: Acceder desde Cualquier Parte
1. Abre ese enlace `https://....trycloudflare.com` en cualquier dispositivo conectado a internet (tu móvil con 4G, tu portátil en la universidad o la tablet de un evaluador).
2. Te aparecerá la pantalla de bienvenida de Jupyter Lab.
3. Introduce el valor de tu `JUPYTER_TOKEN` (el que pusiste en `.env`).
4. **¡Listo!** Ya estás dentro de Jupyter Lab ejecutando análisis en vivo contra tu PostgreSQL 16 sin haber gastado ni un solo céntimo.

---

## 3. Trabajo en Local (Sin Internet / Sin Túnel)

Si estás trabajando en tu propia casa y no necesitas acceder desde fuera:

```powershell
docker compose up -d
```
Acceso directo en tu navegador: [http://localhost:8888](http://localhost:8888)  
Token: El configurado en `JUPYTER_TOKEN`.

---

## 4. El Cuaderno de Calidad y Análisis Sísmico

Una vez dentro de Jupyter Lab, dirígete a la carpeta `work/` y abre:  
📄 `auditoria_calidad_sismica.ipynb`

El cuaderno está configurado para conectarse de forma transparente tanto dentro de Docker (`postgres:5432`) como en local (`localhost:5432`) y cubre los requisitos de la rúbrica oficial para **Sobresaliente (9–10)**:
- **Vista analítica `v_calidad_datos`:** KPIs de ingesta y porcentajes de completitud.
- **Dimensiones de Calidad:** Nulos en magnitud/profundidad, rangos de coordenadas válidas y unicidad de IDs de USGS.
- **Auditoría de Cuarentena (Antes vs Después):** Gráfica de barras con los motivos de descarte de la cola `eventos_cuarentena`.
- **EDA y Ley de Gutenberg-Richter:** Distribución de magnitudes $\log_{10} N = a - bM$ y dispersión hipocentral.
- **Auditoría Point-in-Polygon:** Comparación entre sismos continentales (asignados a países de Natural Earth) y sismos en aguas abiertas (`MAR`).

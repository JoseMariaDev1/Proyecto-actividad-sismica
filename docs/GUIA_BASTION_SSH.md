# 🛡️ Guía del Bastión SSH Endurecido + Cloudflare Tunnel

Esta guía documenta la arquitectura de **doble perímetro (Defense in Depth)** implementada en el **Observatorio Sísmico**:
1. **Plano Web HTTPS (`cloudflared`):** Acceso rápido desde cualquier navegador a **Jupyter Lab** mediante Cloudflare Quick Tunnel + `JUPYTER_TOKEN`.
2. **Plano Administrativo (`bastion`):** Servidor bastión SSH endurecido (`sismos-bastion`, Alpine + OpenSSH) como único punto de entrada administrativo a la red interna `sismos-net`.

---

## 1. Aislamiento de Red y Seguridad

En [compose.yaml](file:///c:/Users/pacol/Desktop/Proyecto%201trimestre/Proyecto-actividad-sismica/compose.yaml):
- `postgres` (`5432`), `kafka` (`29092`) y `jupyter` (`8888`) quedan enlazados únicamente a `127.0.0.1` (no accesibles desde la red local ni Internet).
- El contenedor **`sismos-bastion`** expone el puerto `2222` con las siguientes medidas de endurecimiento (*hardening*) en [Dockerfile.bastion](file:///c:/Users/pacol/Desktop/Proyecto%201trimestre/Proyecto-actividad-sismica/Dockerfile.bastion):
  - `PermitRootLogin no`: Prohibido el acceso como `root`.
  - `PasswordAuthentication no`: Prohibido el acceso por contraseña (inmune a fuerza bruta).
  - `PubkeyAuthentication yes`: Solo permite acceso mediante clave criptográfica Ed25519/RSA autorizada en `bastion/authorized_keys`.
  - `AllowUsers bastion`: Usuario único sin privilegios.
  - `AllowTcpForwarding yes`: Habilitado para crear túneles SSH cifrados (`-L`) hacia los contenedores internos.

---

## 2. Cómo ponerlo operativo (Paso a Paso)

### Paso 1: Generar tu clave SSH (si no tienes una)
En PowerShell (Windows 10/11 ya incluye OpenSSH):
```powershell
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\id_ed25519_sismos" -C "observatorio-sismos-bastion"
```

### Paso 2: Autorizar tu clave pública en el bastión
Copia tu clave pública (`.pub`) al fichero `bastion/authorized_keys` (este fichero está en `.gitignore` para no mezclar claves personales en Git):
```powershell
Copy-Item "$env:USERPROFILE\.ssh\id_ed25519_sismos.pub" "bastion\authorized_keys" -Force
```

### Paso 3: Arrancar toda la arquitectura
```powershell
docker compose --profile remote up -d --build
```
Verifica que `sismos-bastion` está `healthy` y obtén el enlace HTTPS de Jupyter:
```powershell
docker compose ps
docker compose logs cloudflared | Select-String "trycloudflare.com"
```

---

## 3. Cómo conectarte usando el Bastión SSH

### A. Abrir una sesión interactiva en el bastión (diagnóstico interno)
```powershell
ssh -p 2222 -i "$env:USERPROFILE\.ssh\id_ed25519_sismos" bastion@localhost
```
Dentro del bastión tienes `psql` y `nc` instalados para comprobar servicios internos sin exponerlos:
```sh
nc -zv postgres 5432
nc -zv kafka 9092
psql -h postgres -U sismo -d sismos -c "SELECT * FROM v_calidad_datos;"
```

### B. Túnel SSH cifrado para DBeaver / pgAdmin / Jupyter (Port Forwarding)
Desde otro ordenador en la red (sustituyendo `localhost` por la IP del servidor o tu IP de Tailscale/router):
```powershell
ssh -N -p 2222 -i "$env:USERPROFILE\.ssh\id_ed25519_sismos" `
  -L 15432:postgres:5432 `
  -L 18888:jupyter:8888 `
  bastion@<IP-DEL-SERVIDOR>
```
Con ese túnel abierto:
- Conecta **DBeaver / pgAdmin** a `localhost:15432` (el tráfico viaja cifrado por SSH hasta `postgres:5432`).
- Abre **Jupyter Lab** en `http://localhost:18888`.

### C. Acceso desde fuera de casa (100% gratis)
- **Para Jupyter en navegador:** usa directamente el enlace `https://*.trycloudflare.com` de `cloudflared` (funciona aunque tengas CGNAT).
- **Para el bastión SSH desde fuera:**
  - *Con IP pública sin CGNAT:* abre solo el puerto `2222/TCP` en tu router hacia tu PC (es seguro porque `PasswordAuthentication` está desactivado).
  - *Con CGNAT / sin tocar el router:* instala **Tailscale** (gratis) en tu PC y tu portátil, y conéctate usando `bastion@<IP-Tailscale>`.

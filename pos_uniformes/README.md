# POS Uniformes

Repositorio principal del POS en Python con soporte de trabajo diario desde macOS y validacion final en Windows.

## Antes de empezar

- **Rama viva:** `chore/reorganizacion-repo`. De ahí actualiza la tienda y de ahí salen las ramas de trabajo. `main` se quedó en julio de 2026.
- **Mapa del código:** [docs/ARQUITECTURA.md](./docs/ARQUITECTURA.md), con los programas, las capas, las carpetas y las pruebas.
- **Cómo hacer un cambio sin romper nada:** [docs/protocolo_cambios.md](./docs/protocolo_cambios.md).
- **Documentación viva:** el vault de Obsidian, fuera del repo. Índice de los documentos técnicos: [docs/README.md](./docs/README.md); lo viejo está en [docs/_historico/](./docs/_historico/README.md).
- **Pruebas:** desde esta carpeta, `python -m pytest tests --fast -q` (segundos) o `python -m pytest tests -n 6 --dist load -q` (todo). El CI corre `--fast` en cada push y PR a la rama viva.

## Objetivo de portabilidad

La forma recomendada de trabajar es:

- Mac para desarrollo diario
- Windows para validacion final y build del `.exe`
- mismo codigo fuente en ambas maquinas via `git`
- configuracion local fuera del repo usando `pos_uniformes.env`

El ejecutable de Windows se genera en Windows. El codigo fuente y el flujo de pruebas si pueden vivir sin problema en ambas PCs.

## Flujo recomendado Mac + Windows

1. Programa y prueba cambios en tu Mac.
2. Sube el codigo a un remoto privado con `git push`.
3. En Windows haz `git pull`.
4. Corre migraciones si hubo cambios de base:

```bash
python -m alembic upgrade head
```

5. Valida la app en Windows:

```bash
python -m pos_uniformes.main
```

6. Cuando todo este bien, genera la build final en Windows:

```powershell
scripts\build_windows_bundle.ps1
```

Si tienes una PC Windows dedicada solo a empaquetar, puedes automatizar ese paso con:

```powershell
py scripts\windows_build_runner.py --branch codex/etiquetas-windows --with-precheck
```

Ese wrapper hace `git pull`, prepara `.venv`, instala dependencias y deja listo `dist\POSUniformes-<VERSION>-windows.zip`.

## Setup rapido de desarrollo

Desde la raiz del proyecto, en cualquiera de las dos maquinas:

```bash
python scripts/setup_dev_env.py
```

Ese script:

- crea `.venv` si no existe
- instala dependencias de runtime y build
- crea `pos_uniformes.env` local si aun no existe
- te deja los siguientes comandos para migrar y arrancar

Tambien puedes verlo sin ejecutar cambios:

```bash
python scripts/setup_dev_env.py --dry-run
```

## Configuracion local

El archivo local de cada maquina debe ser `pos_uniformes.env`.

- no se comparte entre maquinas
- no se sube al repo
- puede apuntar a bases distintas o a la misma base PostgreSQL

Usa como base:

- [pos_uniformes.env.example](./pos_uniformes.env.example)

## Git entre ambas PCs

Si todavia no tienes remoto, crea uno privado en GitHub, GitLab o Bitbucket y luego configuralo una sola vez:

```bash
git remote add origin <tu-remoto-privado>
git push -u origin chore/reorganizacion-repo
```

Despues el flujo diario queda asi:

En Mac (las ramas de trabajo salen de la rama viva):

```bash
git checkout -b tu-rama origin/chore/reorganizacion-repo
git add .
git commit -m "mensaje"
git push -u origin tu-rama
```

En Windows:

```bash
git fetch
git pull
```

Si quieres un comando unico para recibir cambios sin pisar trabajo local por accidente:

```bash
python scripts/receive_updates.py
```

Para recibir una rama especifica, por ejemplo `codex/etiquetas-windows`:

```bash
python scripts/receive_updates.py --branch codex/etiquetas-windows
```

## Notas importantes

- `.venv` no se copia entre sistemas operativos; cada maquina crea la suya.
- `pos_uniformes.env` tampoco se comparte; cada maquina usa su propia configuracion.
- Si la app marca que la base esta desactualizada, corre `python -m alembic upgrade head`.
- La API móvil firma las sesiones con una llave propia de cada máquina (`data/api_secret.key`, se genera sola). Al actualizar desde una versión anterior, cada quien vuelve a entrar con su PIN una vez. La copia de solo consulta de la casa (`POS_PWA_MODO=casa`) y `requirements-api.txt`: ver [docs/pwa_casa.md](./docs/pwa_casa.md).
- Si quieres empaquetar para Windows, usa la guia detallada de [WINDOWS_SETUP.md](./WINDOWS_SETUP.md).

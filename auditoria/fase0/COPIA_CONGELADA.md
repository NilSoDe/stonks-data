# Copia congelada de los datos del backtest

## Ubicación exacta

Ficheros privados del proyecto Stonks en claude.ai, carpeta `auditoria/congelado/`. Dentro de una sesión de Claude del
proyecto se ve como `/mnt/project-files/auditoria/congelado/` (enlace a `/mnt/attach/project-files/`, un almacén de
ficheros remoto montado con rclone). No está en el repositorio porque el repositorio es público.

```
auditoria/congelado/
  MANIFEST_CONGELADO.csv           ruta, bytes, sha256 de los 13 ficheros siguientes
  datos/      candidatas.json, meta.json, faltan.txt, resultado.json, puntuadas.json,
              afinado.json, afinado_elegidas.json, prices.pkl   (copias byte a byte de backtest/out/)
  auxiliares/ prices.py (script suelto que generó prices.pkl) y sus tres logs de descarga
  codigo/     stonks-data_1ccd517.tar.gz  (git archive de backtest, scripts, templates, .github y requirements.txt en 1ccd517)
```

La descarga nueva de E0002 está aparte, en `auditoria/E0002/` (con `MANIFEST_E0002_DESCARGA.csv`), para que las dos
ejecuciones no compartan ficheros.

El manifiesto también está versionado en Git: `auditoria/fase0/MANIFEST_CONGELADO.csv` en la rama `auditoria`
(y `auditoria/fase0/MANIFEST_E0002_DESCARGA.csv`). La verificación usa el de Git, que no depende de la propia copia.

## Permisos

- **Acceso:** el proyecto es privado y solo pertenece a NSD. Pueden leer y escribir estos ficheros NSD y las sesiones
  de Claude de este proyecto. Nadie más de la organización puede unirse al proyecto.
- **Permisos de fichero:** el almacén no aplica permisos Unix. Los ficheros aparecen como `-rw-r--r--` y un `chmod 444`
  no tiene efecto (probado el 12/12/2026). No se pueden marcar como solo lectura.
- **Protección real:** cualquier cambio de un solo byte rompe el SHA-256. Los scripts de la auditoría verifican el
  manifiesto antes de usar la copia y se detienen si algo no cuadra. El manifiesto de Git queda en el historial de la
  rama, así que una copia alterada se detecta aunque alguien reescriba también el manifiesto que está junto a los datos.

## Persistencia

Los ficheros del proyecto viven en el almacén remoto, no en el contenedor de la sesión. Sobreviven al cierre de la
sesión y del contenedor y los ve cualquier sesión nueva del proyecto. Comprobado así:

1. **Subida completa:** rclone marca los 14 ficheros como subidos (`Dirty: false`) y la huella MD5 que devuelve el
   almacén coincide con el MD5 de cada fichero local (14 de 14 en la copia congelada y 5 de 5 en la descarga de E0002).
2. **Recuperación en este contenedor:** ver abajo.
3. **Recuperación desde otro contenedor:** ver abajo.

## Método de recuperación

Desde cualquier sesión de Claude del proyecto, con una copia de la rama `auditoria`:

```bash
python3 -I auditoria/scripts/recuperar_congelado.py \
  /mnt/project-files/auditoria/congelado  <carpeta_nueva> \
  https://raw.githubusercontent.com/NilSoDe/stonks-data/auditoria/auditoria/fase0/MANIFEST_CONGELADO.csv
```

Para la descarga de E0002, el origen es `/mnt/project-files/auditoria/E0002/descarga` y el manifiesto
`.../auditoria/fase0/MANIFEST_E0002_DESCARGA.csv` (sus rutas son relativas a `descarga/`).

El script copia cada fichero del manifiesto a una carpeta nueva, calcula su SHA-256 y termina con código 1 si falta
algo o algún hash no coincide. NSD también puede descargar los ficheros desde la biblioteca del proyecto y comprobarlos
con `sha256sum` frente al manifiesto.

## Pruebas de recuperación

| Prueba | Dónde | Resultado |
| --- | --- | --- |
| Huellas MD5 del almacén frente a los ficheros locales | este contenedor | 14/14 congelado y 5/5 E0002; todos subidos |
| R1: `congelado` con manifiesto de Git | este contenedor | 13/13 correctos (16:43 UTC) |
| R3: `E0002/descarga` con manifiesto de Git | este contenedor | 3/3 correctos (16:43 UTC) |
| R4: `congelado` con manifiesto de Git | **otro contenedor, caché vacía** | 13/13 correctos (16:44:55 a 16:45:05 UTC) |
| R5: `E0002/descarga` con manifiesto de Git | **otro contenedor, caché vacía** | 3/3 correctos (16:45:05 a 16:45:12 UTC) |

R2 fue un error de uso (origen `E0002` en vez de `E0002/descarga`) y se repitió bien como R3. Detalle en
`fase0/INFORME_CIERRE_FASE0.md`.

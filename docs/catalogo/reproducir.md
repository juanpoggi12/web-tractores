# Reproducción del análisis

Se necesita Python 3.12, `openpyxl` y acceso al original F-001 en la unidad privada del equipo. El runtime de Codex usado para el análisis incluye `openpyxl`. Ejecutar desde la raíz del repositorio y sustituir las rutas de ejemplo por las del equipo.

```powershell
python -X utf8 scripts/catalogo/inventariar_fuente.py --source 'RUTA_AL_EXCEL' --source-id F-001 --expected-sha256 6188ec5d8952098514e46354ce14c4cd481141e252d5cd0788423e56436644ea
python -X utf8 scripts/catalogo/explorar_fuente.py --manifest 'RUTA_AL_MANIFIESTO' --bloque mapa
python -X utf8 tests/test_catalog_inventory.py --source 'RUTA_AL_EXCEL'
python -X utf8 tests/test_catalog_exploration.py --manifest 'RUTA_AL_MANIFIESTO'
```

El inventario genera el `manifest.json` en el directorio de la versión dentro de `data/catalogo/`. La etapa 2A verifica el resguardo y genera `resultados.json`, `seleccion.json` y `resumen.md` bajo `etapa-02/<identificador>` en ese directorio. Cada versión del análisis queda identificada por la fuente, la configuración, el script y el entorno. Los informes completos incluyen datos comerciales y se comparten por la unidad privada.

Las comparaciones conservan los originales y utilizan una clave auxiliar para espacios, mayúsculas y Unicode NFKC. Los códigos se mantienen textuales. Los nulos y el texto vacío se contabilizan como faltantes. Los espacios, ceros e indicadores tienen tratamiento diferenciado. Los totales por segmento y formato excluyente se concilian con la fuente, y las señales que pueden coincidir en una fila se cuentan por separado.

El bloque `detalle` recibe el registro local de revisión de 2A mediante `--revision`. Sus campos son `status` con valor `reviewed`, `source_sha256`, `map_result_path` relativo al manifiesto, `map_result_sha256` y `decision_reference`.

```powershell
python -X utf8 scripts/catalogo/explorar_fuente.py --manifest 'RUTA_AL_MANIFIESTO' --bloque detalle --revision 'RUTA_AL_REGISTRO_DE_REVISION'
```

El resultado de 2B contiene los recuentos por relación entre códigos, la distribución por proveedor, las referencias compartidas, los grupos de base y sufijo y las señales textuales. Las comparaciones exactas y auxiliares entre filas se registran por separado. Las coincidencias de nombre se usan como señal de revisión. `seleccion.json` conserva hasta cinco ejemplos por patrón, con sus localizadores. El informe, las decisiones de revisión por grupo y la consulta para Orlandini acompañan estos resultados en el material privado.

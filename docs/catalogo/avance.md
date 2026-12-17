# Avance del catálogo

## Etapa 1 · Inventario y resguardo

Se registró una hoja visible, 22 columnas y 12.507 filas de datos. El formato interno es OOXML y el resguardo conserva los bytes y la extensión de origen. Se verificaron la huella, las dimensiones, los tipos de celda y los faltantes de las 22 columnas. El diccionario completo se conserva con los materiales de trabajo del equipo.

## Etapa 2A · Mapa general

Las mediciones abarcan las 12.507 filas de F-001. Los cruces por proveedor, marca y rubro muestran que la disponibilidad de información varía entre grupos de origen.

| Indicador | Filas | Denominador |
| --- | ---: | ---: |
| Rubro informado | 333 | 12.507 |
| Marca ausente | 2.945 | 12.507 |
| Código externo ausente | 2.230 | 12.507 |
| Descripción ausente | 11.964 | 12.507 |
| Descripción idéntica al nombre | 404 | 543 descripciones informadas |
| Descripción con texto diferente | 139 | 543 descripciones informadas |
| Filas en grupos con nombre repetido | 1.670 | 12.507 |
| Códigos internos con cero inicial | 156 | 12.507 |

Los 333 rubros informados corresponden a dos proveedores con distintas convenciones. Hay 426 grupos de nombres iguales, cuya correspondencia comercial queda por investigar. Una descripción con texto diferente requiere revisión para determinar si aporta información útil.

Se eligieron 216 filas diagnósticas de forma determinista. La selección conserva el localizador y cada motivo de inclusión y sirve para examinar convenciones con ejemplos concretos. Las tasas y distribuciones de este informe se calcularon sobre la fuente completa.

## Etapa 2B · Origen de códigos e identidad

Se compararon los códigos tal como aparecen en las 12.507 filas de F-001. El proveedor registrado se usó para contrastar el origen y formato de los códigos.

| Relación dentro de la fila | Filas |
| --- | ---: |
| Código interno y externo iguales | 10.257 |
| Código externo con menos ceros iniciales | 20 |
| Código externo ausente | 2.230 |

Los códigos coinciden en el 99,81 % de las filas con externo informado. Los 20 casos de ceros iniciales corresponden a una misma denominación genérica y tienen el proveedor vacío. Hubo tres cruces exactos donde el código externo de una fila coincide con el interno de otra. En los tres casos se observan descripciones de piezas diferentes.

Los formatos muestran convenciones asociadas al proveedor. La coincidencia de textos es compatible con reutilizar referencias del distribuidor como códigos internos, y también con copiar un campo durante la importación o exportación. La procedencia exacta requiere el mapeo del sistema o ejemplos de las listas originales.

### Candidatos revisados

| Resultado de la revisión | Grupos |
| --- | ---: |
| Diferencia observada en los textos | 25 |
| Candidato a confirmar | 29 |
| Evidencia insuficiente | 41 |

Se revisaron 95 grupos, tres por referencia compartida y 92 por base con sufijo. Las señales de código abarcan 190 filas. Otras 1.616 filas tienen nombres repetidos sin una señal de código de las analizadas. Las 54 filas que presentan ambas señales ya están contadas entre las 190. Los grupos son casos de revisión y sus tamaños describen filas, no piezas únicas.

La inspección de 50 ejemplos registró fragmentos de medidas, dientes, roscas, orientaciones y modelos. El equipo puede usar la evidencia detallada para decidir qué atributos merece probar en el piloto. Las conclusiones sobre identidad y variantes se contrastarán con las respuestas de Orlandini.

## Decisiones y consulta pendiente

- Las claves auxiliares sirven para comparar. La versión original de cada código, incluidos ceros y sufijos, sigue siendo la referencia del análisis.
- La etapa 2B se centró en la identidad de los artículos. La selección definitiva de columnas se revisará al preparar la carga.
- La consulta privada para Orlandini reúne cinco temas con ejemplos localizados: origen del código externo, ceros iniciales, sufijos, nombres genéricos y registros administrativos.
- Los casos que requieren información del sistema pasan al borrador de consulta del piloto.

## Ampliación de 2B · `PRODUCTO`

Se analizaron las 12.507 filas. Los primeros términos y frases frecuentes mezclan tipos de pieza, presentaciones y convenciones de escritura. Por ejemplo, una denominación de dirección aporta información sobre el tipo de repuesto, mientras que una indicación de juego informa cómo se presenta. Se ajustaron los detectores con 80 ejemplos de desarrollo y se revisaron 120 casos de evaluación repartidos en 91 filas distintas. Los nombres del conjunto de desarrollo quedaron fuera de la evaluación.

| Señal en `PRODUCTO` | Filas donde aparece | Lectura de la revisión |
| --- | ---: | --- |
| Referencia presente en otra columna de la misma fila | 5.069 | Coincidencia literal con el código. |
| Abreviaturas seleccionadas | 805 | La expansión depende del contexto. |
| Medidas con unidad escrita | 747 | La función de la medida y las fracciones mixtas requieren revisión. |
| Juego, kit o reparación | 556 | Candidata a indicar presentación. |
| Dientes o estrías | 521 | La notación puede expresar varias cantidades o tipos de dentado. |
| Orientación lateral | 223 | El tipo de orientación depende de la pieza o conexión. |
| Rosca o tipo de conexión | 191 | Conviene conservar la relación entre cada extremo y su medida. |
| Etiqueta explícita de modelo | 26 | Puede introducir un modelo, una versión o un intervalo. |

Las señales se superponen y cuentan fragmentos como candidatos. La muestra registró dos capturas incorrectas, una fracción mixta cortada y una indicación de modelo que absorbió parte de otra expresión. La evaluación documenta esos límites con los textos y localizadores en el área privada.

### Aporte de `DESCRIPCION`

De las 139 descripciones distintas del nombre, 79 repiten el comienzo de `PRODUCTO` y omiten el fragmento final. En 38, una comparación de codificación reproduce el nombre. **Las otras 22 agregan dimensiones en milímetros ausentes de `PRODUCTO`.** Es evidencia para conservar `DESCRIPCION` como apoyo en el piloto, especialmente donde tenga información propia.

El borrador de consulta para Orlandini distingue las observaciones comprobadas de las preguntas pendientes sobre códigos, dimensiones, conexiones, conteos y modelos.

## Etapa 3 · Piloto de fichas y búsqueda

Se revisaron 60 filas de F-001 en dos grupos de 30, uno para ajustar las reglas y otro para evaluar la versión fijada. En la evaluación, la búsqueda exacta por código interno acertó en 30 de 30 casos. La ficha objetivo apareció entre los primeros cinco resultados en 18 de 21 consultas por nombre y se conservaron las alternativas esperadas en 8 de 8 consultas genéricas.

El [informe del piloto](piloto.md) documenta el método, el alcance y los tres fallos de búsqueda que siguen abiertos. Las fichas, los casos detallados y el borrador actualizado para Orlandini quedaron en el área privada. El piloto se ejecutó localmente.

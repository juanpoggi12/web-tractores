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
- Precio, IVA y la selección de columnas se revisarán al preparar el modelo. Esta entrega se centra en la identidad de los artículos.
- La consulta privada para Orlandini reúne cinco temas con ejemplos localizados: origen del código externo, ceros iniciales, sufijos, nombres genéricos y registros administrativos.
- La próxima etapa será la propuesta y el piloto del modelo. Las respuestas se incorporarán a los casos que dependen de ellas.

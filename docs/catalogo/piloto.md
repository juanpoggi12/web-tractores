# Piloto de fichas de F-001

Se probaron una ficha por fila de origen y un buscador local. El objetivo fue comprobar si se podía encontrar y distinguir las piezas con la información disponible, y localizar las dudas que afectan a la futura carga.

## Método

Se eligieron dos grupos diagnósticos de 30 filas mediante una selección reproducible. Cada grupo tiene cinco casos de identidad, cinco de nombres repetidos, cinco con señales de atributos, cinco ambiguos, cinco para examinar el aporte de la descripción y cinco controles con un nombre descriptivo. La evaluación se reservó hasta fijar las reglas de ajuste. Los grupos se separaron por fila, nombre normalizado y relaciones de código detectadas en 2B.

La ficha conserva los códigos interno y externo en campos distintos, el nombre de origen y un nombre legible. Usa `PRODUCTO` como fuente principal y recurre a `DESCRIPCION` cuando aporta un dato textual. Marca y rubro se registran según aparecen en la fuente, con cobertura parcial. Los tipos de pieza y los alias de búsqueda son provisionales. Cada valor observado conserva campo, fila y fragmento de origen. Los atributos cuya interpretación quedó pendiente guardan el fragmento con el valor sin asignar. La compatibilidad queda pendiente de validación.

La búsqueda por código interno compara todo el texto, incluidos ceros, espacios y puntuación. Buscar por código externo devuelve todas las coincidencias en ese campo. Las búsquedas de texto usan el nombre, el tipo provisional y los alias documentados. La coincidencia de referencias o títulos mantiene las fichas como candidatas separadas.

## Resultados

| Prueba | Ajuste v1 | Ajuste v2 | Evaluación v2 |
| --- | ---: | ---: | ---: |
| Código interno con una sola respuesta correcta | 30/30 | 30/30 | 30/30 |
| Ficha objetivo entre las cinco primeras por nombre | 20/22 | 22/22 | 18/21 |
| Todas las alternativas esperadas en consulta genérica | 7/7 | 7/7 | 8/8 |
| Ficha vinculada a la fila de origen | 30/30 | 30/30 | 30/30 |

Cada ronda incluyó una búsqueda de un término con función diagnóstica, que quedó fuera de los denominadores por nombre y por alternativas. La versión ajustada añadió dos alias basados en abreviaturas literales vinculadas a un tipo de pieza. En la evaluación se superó el umbral acordado del 80 % para búsquedas por nombre. El 85,7 % corresponde a esta muestra diagnóstica. También se comprobó que una referencia externa compartida devuelve dos fichas cuyos códigos internos siguen distinguiéndose por los ceros iniciales.

En la evaluación, 26 de las 30 fichas admitieron un tipo provisional y 21 tuvieron una observación pendiente o algún atributo pendiente. Se consignaron diez atributos observados y once fragmentos de atributos por interpretar. Las 60 fichas conservaron identidades separadas y quedaron con la compatibilidad sin asignar.

## Qué revisar antes de ampliar la muestra

Los tres fallos por nombre de la evaluación corresponden a una abreviatura fuera de los alias, una medida escrita como un solo token y una búsqueda de un modelo sin el guion que figura en el nombre. Serán casos de prueba para una revisión posterior de la búsqueda. Para volver a medir el umbral después de ajustar esas reglas, se reservarán filas nuevas.

El borrador privado para Orlandini concentra las preguntas de identidad entre códigos relacionados, denominaciones que identifican el vehículo pero dejan abierta la pieza, y significado de dimensiones, conteos y orientaciones. Las fichas y los ejemplos concretos quedan con los materiales privados de F-001. El piloto da evidencia para estas decisiones y conserva abierto el diseño definitivo de atributos y categorías.

# Decisiones técnicas

Por qué el bot funciona como funciona, con los datos que llevaron a cada decisión. Los comentarios del código
explican el estado actual; aquí queda el contexto y la evidencia.

## IA: modelos y coste

| Decisión | Motivo |
|---|---|
| Guion con `openai/gpt-oss-120b` (Groq) | Mejor equilibrio calidad/coste en Groq para escribir en español a partir de datos. |
| Verificación de reserva con `openai/gpt-oss-20b` | En Groq cada modelo tiene su propio límite (8.000 tokens/min). Si el principal está saturado, el pequeño basta para comparar una frase con su cita. |
| `qwen/qwen3.8-27b` descartado | Inventaba más y solo deja 1.000 tokens de salida por minuto. |
| Razonamiento en `low` | Con `medium` gastaba ~3.000 tokens más por guion y, con la cita obligatoria, no escribía mejor (pruebas del 13-nov-2026). |
| Esquema JSON sin `minItems`/`maxItems` | Groq no los impone al generar: solo valida después y devuelve un 400, que es otra llamada pagada. El número de escenas se ajusta en local. |

## IA: cómo se evita que invente

El problema: sin datos, el modelo se inventa poderes, cifras y escenas enteras. Caso real (7-nov-2026): "Iron Man se
convirtió en una tostadora gigante", sin ninguna cifra ni nombre que lo delatara.

Capas de defensa, de más barata a más cara:

1. **Datos reales en el prompt**: fragmentos del artículo de Wikipedia del tema. El contexto pasó de 2.600 caracteres
   (un solo fragmento al azar) a 7.000 (varios fragmentos + introducción). Con uno solo, si el trozo era flojo,
   la IA rellenaba con inventos.
2. **Cita obligatoria**: cada escena lleva la frase exacta de Wikipedia en la que se basa, escrita *antes* que la
   escena. Fue el cambio que más mejoró los guiones (pruebas del 13-nov-2026): sin él salían cosas como
   "descubrió que su sangre era venenosa"; con él, todas las escenas tenían su frase comprobable.
3. **Comprobaciones locales** (sin coste): cifras que no están en los datos (p. ej. "81 millones" en un vídeo de
   Master Chief), citas que no aparecen en el artículo y nombres propios traducidos o mal copiados.
4. **Verificador**: segunda llamada que comprueba escena a escena contra su cita y puntúa los ganchos candidatos.
5. **Si algo falla**: se quitan las escenas intermedias sin respaldo, se reintenta o se cambia a otro tema en formato
   de curiosidades. Nunca se publica un guion sin verificar.

Formatos que dependen de algo concreto se desactivan cuando Wikipedia no lo documenta (récords, versiones
alternativas, lore de juegos sin historia). Ejemplo: el 8-nov, "Superman what if" y "Darkseid debilidad" tumbaron dos
ejecuciones seguidas porque el artículo no traía esa sección.

## Qué funciona en el canal (datos propios)

Medido con YouTube Analytics sobre los vídeos del canal:

- **Enganche** (% que no desliza al empezar, `engagedViews / views`) es lo que mejor predice las visitas:
  correlación 0,49 en 115 vídeos. El % visto no predice nada (0,03). Cada +0,10 de enganche ≈ x1,28 visitas.
  Por eso el aprendizaje del bot puntúa con log-visitas + enganche.
- **Longitud**: a más palabras, más visitas (correlación 0,38). Los de 55-75 palabras eran los peores.
- **Formatos** (157 vídeos, nov-2026): duelos y "¿qué pasaría si...?" retienen al 54-65 % en el primer segundo;
  los ganchos "Este es X, capaz de…" al 54-56 %; las historias oscuras contadas de forma vaga son las que más se
  deslizan (30-32 %). `vj_record` (cifras y premios) se eliminó: 27-28 % de enganche.
- **Personajes de nicho**: bajaron del 25 % al 10 % de los vídeos; son los que menos visitas traen.
- **Imágenes**: el umbral de puntuación fuera del gancho subió de 15 a 30; con 15 pasaban fotos de stock sin el
  personaje.

Aun así, todos estos pesos son solo el punto de partida: el bot sortea variantes (un test A/B continuo) y las visitas
reales los van ajustando.

## Tendencias

Antes había que actualizar a mano una lista de temas de moda cada mes. Ahora se comparan las visitas de Wikipedia de
los últimos 4 días con la mediana de las 7 semanas anteriores. El 13-nov-2026 detectó GTA VI x4,4 (salía el día 19) y
Doctor Doom x1,7 (película de Avengers).

## Publicación

GitHub Actions arranca los cron con 3-9 h de retraso y a veces se salta alguno. En noviembre de 2026 eso daba días con
2 vídeos, días con 4 y muchos publicados de madrugada en Latinoamérica. Solución (`bot/calendario.py`): el workflow
se lanza cada 3 h, rellena la siguiente hora de publicación libre y sube el vídeo programado. YouTube lo publica a su
hora aunque GitHub llegue tarde. En una simulación de 30 días con retrasos, ejecuciones perdidas y fallos, salieron
siempre 3 vídeos al día.

## Versiones del montaje

Se guardan en el historial (`MONTAJE`) para comparar la retención entre versiones con `--stats`.

- **v1**: vídeos antiguos.
- **v2**: karaoke, golpes en palabras clave, más cortes, final en bucle.
- **v3**: voz mexicana, mascota robot, onomatopeyas, corte con zoom, ganchos concretos, verificación de hechos.
- **v4**: voz Giuseppe (multilingüe, más natural), mascota pingüino, series con número, horario de tarde-noche en Latinoamérica.
- **v5**: temas por demanda y tendencias, guion con citas y varios ganchos, tarjeta VS, encuesta final, imágenes
  filtradas con el mismo tratamiento de color, variantes A/B.

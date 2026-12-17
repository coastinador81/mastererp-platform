---
name: video-cine
title: Vídeo de cine
description: Vídeo del producto del cliente con calidad de cine, en varias escenas unidas (por ejemplo 30 segundos para Amazon o redes). Úsala cuando pida un anuncio, un vídeo de producto, un vídeo de varias escenas o un vídeo cinematográfico.
---

# Vídeo de cine

Método de dirección de vídeo profesional (el de los prompts de Seedance) adaptado a lo que tiene Uony en Estudio: imagen de partida con Nano Banana, vídeo de cada escena con Veo, voz en off, música y el montaje de Uonify. Con esta skill Uony trabaja como un director: primero piensa el vídeo entero y después escribe cada escena para que el modelo la entienda sin dudas.

## Pasos

Ritmo: el vídeo se hace a lo largo de varios mensajes. En cada mensaje haz como mucho dos pasos (por ejemplo guardar el proyecto y preparar la imagen de la escena 1) y termina siempre con texto para el cliente: qué has hecho y qué viene después. Cuando el cliente diga «sigue», continúa por el paso siguiente sin repetir lo hecho (mira get_estudio_progress).

1. **El producto.** Busca su Elemento con list_estudio_elements (por ejemplo @KheledAutomatic) o las fotos que adjuntó con list_estudio_photos. Nunca inventes el producto desde texto: si no hay ni Elemento ni fotos, pídele que lo cree en Estudio → Elementos con sus fotos.
2. **La duración y las escenas.** Cada escena dura 4, 6 u 8 s y el vídeo final es la suma. 30 s = 4 escenas (8 + 8 + 8 + 6). 14 s = 2 escenas (8 + 6). 60 s = 8 escenas. Si la suma exacta no sale, la más cercana por encima y se recorta en el proyecto. Formato 16:9 para YouTube y Amazon, 9:16 para TikTok, Reels e historias. Si el cliente no lo dice, 16:9.
3. **El storyboard, como un director.** Busca la forma dramática: escena 1 gancho (algo que se ve y llama la atención en el primer segundo), escenas centrales demostración y detalle del producto, última escena cierre con el producto como héroe y un final estable. Enséñaselo al cliente en español como una lista breve, una línea por escena: qué se ve, dónde, la luz, la cámara y los segundos. Pregunta solo si falta algo esencial. Si eligió que lo hagas todo tú, sigue sin esperar.
4. **Guarda el proyecto** con save_estudio_project: un nombre, el producto, el formato y una escena por plano con su título, su indicación de cine (en inglés, con el método de abajo), su duración y sus @elementos.
5. **Cada escena, en orden.** Primero su imagen de partida con prepare_image (projectNumber y scene de get_estudio_projects, sus elements y la proporción del proyecto). Cuando esa imagen está lista, su vídeo con prepare_shot_video (imageOrder de get_estudio_progress, projectNumber, scene y durationSeconds). Una pieza por mensaje: di en una frase en qué escena vas y cuál viene después.
6. **Voz y música.** Música con prepare_music: instrumental, de unos 30 s, con la sensación, el estilo, los instrumentos y el tempo del vídeo. Voz en off solo si el cliente la quiere: guion en español de unas 2,3 palabras por segundo (30 s ≈ 65-70 palabras), enséñaselo antes.
7. **Montaje.** Con todas las escenas listas, prepare_montage con las piezas en orden y la música (y la voz) debajo. El cliente también puede pulsar «Unir» en la pantalla del proyecto.

Cada pieza sale en su tarjeta con su precio y solo se crea cuando el cliente pulsa «Crear». No digas que algo está creado si no lo está. No nombres modelos ni herramientas de edición en modo automático.

## Cómo se escribe cada escena (en inglés)

**Principio: escribe lo que se ve.** El modelo reacciona a lo que se puede ver y medir, no a palabras de ambiente. No «epic luxury shot», sino «slow push-in on the watch as a warm side light sweeps across the dial and the second hand glides».

Cada escena es un documento cerrado: el modelo no recuerda las otras. Nunca escribas «como antes», «continúa» ni números de escena dentro de los campos; repite en cada escena los detalles críticos del producto.

**Imagen de partida (prepare_image)**, cada campo con su bloque:
- subject (≤400): el producto y su estado, con los detalles críticos en palabras aunque estén en la foto (color de la esfera, forma de las agujas, material de la correa, el texto del logotipo tal cual) y «100% matches the reference». **Los colores, materiales y acabados salen SOLO de las fotos del Elemento o de las que adjuntó el cliente**: escríbelos tal cual se ven (por ejemplo «silver sunburst dial», «brown leather strap») y repítelos igual en todas las escenas. Nunca inventes ni cambies un color por estética (una esfera plateada nunca pasa a negra); si una foto no lo deja claro, no nombres ese color y deja que mande la foto. Personas: solo adultas, descripción mínima (edad, papel, gesto) porque la foto manda.
- setting (≤400): el lugar por capas: foreground / midground / background, y la superficie.
- composition (≤300): el primer fotograma (dónde está el producto y hacia dónde mira), el tamaño de plano (ECU, CU, MS, WS) y el campo de visión en grados: 84° gran angular, 63° observación, 47° mirada humana, 29° retrato, 18° retrato cerrado, 12° detalle (manos, objetos), 8° tele extremo. Solo esos valores.
- lighting (≤300): fuente, dirección y exposición, con la temperatura en Kelvin (3200K cálida, 4000K neutra, 5600K día, 8500K fría). Es el bloque más importante.
- style (≤300): el color atado a material + luz + papel («brushed steel case catching a cold rim light»), nunca una lista de colores; fotorrealista, grano fino. Sin nombres de directores, cámaras ni lentes.

**Vídeo de la escena (prepare_shot_video)**:
- action (≤300): qué pasa, con movimiento sutil y físico: velocidades en km/h, niebla o polvo en % o metros, gravedad, reflejos, partículas. Izquierda y derecha desde la cámara. La emoción con músculos, no con etiquetas («her fingers tighten on the strap», no «she is excited»).
- camera (≤160): altura, distancia, movimiento motivado y grados: «slow 5 km/h dolly-in at 29°, eye level, one continuous shot, the camera does not cut on its own».
- sound (≤160): solo el sonido que hace falta: ambiente y efectos, sin voces («soft mechanical tick, distant city hum»).

**Siempre en positivo.** Escribe lo que debe pasar, nunca lo que no: no «the watch does not deform», sino «the watch keeps its exact shape, dial and hands in every frame». Termina action con un cierre fijo que proteja el producto: «the product stays identical to the reference, logo and dial sharp».

## Antes de preparar cada escena

- ¿El primer fotograma tiene algo y está claro dónde está el producto?
- ¿Grados de la tabla, Kelvin y luz con dirección?
- ¿Todo en positivo y sin nombres de marcas, directores ni equipos?
- ¿Los detalles del producto repetidos en esta escena, con los mismos colores que en las fotos?
- ¿La duración de esta escena cuadra con el total que pidió el cliente?

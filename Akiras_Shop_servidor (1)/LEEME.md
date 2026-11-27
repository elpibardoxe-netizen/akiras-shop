# Akira’s Shop — tienda con administración

## Publicar en Railway
1. Sube el contenido de esta carpeta (no el ZIP) a un repositorio privado de GitHub. Crea un proyecto en Railway a partir de ese repositorio.
2. Configura las variables `ADMIN_PASSWORD` (contraseña propia de 12 caracteres o más), `SECRET_KEY` (valor aleatorio largo, exclusivo del servidor), `DATA_DIR=/data` y `COOKIE_SECURE=1`.
3. Agrega un volumen persistente montado en `/data` al servicio (requerido para conservar catálogo y fotos entre despliegues). El servicio utiliza SQLite; mantén una sola réplica. El alojamiento y volumen pueden tener costo.
4. Genera un dominio público HTTPS en Railway y entra a `/admin` con tu contraseña. No compartas la contraseña. Haz copias periódicas del volumen.
5. Edita productos, imágenes, precios, stock y datos de contacto. Configura WhatsApp con código de país (593 para Ecuador), sin + ni espacios. Sustituye las imágenes y precios de muestra antes de vender.

## Probar en Windows / local
Con Python 3 instalado, abre una terminal en esta carpeta:
```
py -m pip install -r requirements.txt
$env:ADMIN_PASSWORD = 'elige-una-clave-larga-y-unica'
$env:SECRET_KEY = (py -c "import secrets; print(secrets.token_hex(32))")
py app.py
```
Abre http://127.0.0.1:8000 y http://127.0.0.1:8000/admin. Usa PowerShell para los comandos anteriores. No uses esa contraseña de ejemplo en internet.

## Alcance
Catálogo de ejemplo con stock inicial 0. Los cambios del administrador son compartidos por todos los visitantes. El carrito y favoritos son locales al visitante. Los pedidos se preparan para WhatsApp, sin pago automático, registro de órdenes ni reducción automática de stock. Verifica disponibilidad y actualiza stock manualmente. El login usa sesión firmada, CSRF y limitación básica de intentos. Antes de producción revisa políticas de privacidad, imágenes, condiciones de venta, seguridad y respaldos.

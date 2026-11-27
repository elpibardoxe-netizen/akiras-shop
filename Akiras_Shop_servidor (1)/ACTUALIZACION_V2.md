# Akira’s Shop 2.0 Ecuador + México — actualización sobre la tienda existente

## Antes de actualizar
- Usa el mismo servicio Railway, el mismo volumen y el mismo DATA_DIR=/data. Comprueba que el volumen `akiras-shop-volume` está montado en `/data`. No borres el volumen, `store.db` ni `uploads/`.
- Haz una copia de seguridad del volumen desde Railway (pestaña Backups), según las funciones de tu plan. No sustituyas los datos por seed.json. Si no hay respaldo disponible, no despliegues sobre datos importantes hasta tener una copia.
- Mantén el repositorio privado. Conserva ADMIN_PASSWORD, SECRET_KEY, COOKIE_SECURE=1, DATA_DIR=/data. No pongas credenciales en GitHub.

## Aplicar el ZIP de actualización
1. Extrae `Akiras_Shop_actualizacion_v2_Ecuador_Mexico.zip` en tu PC. Contiene únicamente los archivos que cambian o se añaden; no hay base de datos ni fotos de usuarios.
2. Abre tu repositorio GitHub `elpibardoxe-netizen/akiras-shop` y entra EN la carpeta existente `Akiras_Shop_servidor (1)` (donde ya existen app.py y templates/).
3. Add file > Upload files. Arrastra los elementos **de dentro** de la carpeta extraída: app.py, commerce.py, templates/ y ACTUALIZACION_V2.md; no arrastres la carpeta exterior ni el ZIP. Los archivos con el mismo nombre se actualizan. Conserva static/, requirements.txt, Procfile, railway.toml y seed.json existentes.
4. Commit changes. Comprueba que commerce.py quede junto a app.py y que templates contenga los nuevos HTML. No cambies Root Directory de Railway.
5. En el mismo servicio Railway, despliega el nuevo commit. Si Auto deploy está desactivado, en Settings > Source pulsa Enable si quieres permitir despliegues automáticos, o usa el control de despliegue del commit más reciente si aparece. No basta con reiniciar una imagen antigua. Revisa Deployments y los logs. No crees un proyecto nuevo.
6. Las nuevas tablas se crean con CREATE TABLE IF NOT EXISTS; los productos y configuraciones previos no se reemplazan. Mantén una sola réplica para SQLite y el volumen.
7. Abre /admin y sigue Resumen o abre /admin/commerce. Comprueba catálogo y ajustes. Mi cuenta está en la cabecera pública.

## Configurar antes de vender
- Países de entrega: Ecuador (24 provincias) y México (32 entidades). Habilita tarifas por región en USD. México exige colonia y CP de 5 dígitos; Ecuador acepta CP opcional de 6 dígitos. No se valida contra un padrón postal. Se conservan tarifas existentes de ambos países y pedidos anteriores. El retiro requiere configurar el país del punto de retiro si estaba habilitado.
- Moneda: se mantienen todos los importes existentes en USD, sin conversión ni cambio de significado. Los costos y tarifas nuevas también se introducen en USD. Si deseas MXN, realiza una migración monetaria separada que preserve los pedidos históricos. Verifica que las transferencias y los enlaces de tarjeta permitan cobrar el importe y la moneda exactos; si no, no habilites ese método. Las instrucciones pueden incluir CLABE y SPEI cuando dispongas de cuenta compatible, nunca contraseñas.
- Vencimiento de cupones: fecha local de Guayaquil (misma regla para ambos países).
- Pagos y envíos: datos bancarios de recepción por país, o instrucciones generales de respaldo (no claves), tarifas reales de cada provincia o estado, retiro opcional, condiciones y política de privacidad. Una región vacía no permite envío. Cero es envío gratuito. No hay integración con cotizaciones de transportistas.
- Tarjetas: método de enlace externo por pedido, desactivado inicialmente. Contrata un proveedor que admita cobros para clientes de Ecuador y México y liquidación compatible con tu cuenta y moneda USD, genera enlaces por monto exacto y configura únicamente sus dominios HTTPS autorizados. El administrador pega el enlace de cada pedido y verifica el ingreso real en el proveedor antes de marcar pagado. No hay captura automática, webhook, validación automática de cobros, reembolsos ni almacenamiento de datos de tarjeta. Si PayPal no ofrece tarjetas a tu cuenta/comprador, usa un proveedor compatible. Para cancelar, desactiva el enlace en el proveedor antes de devolver stock.
- Costos: registra costos unitarios antes de recibir pedidos. El margen estimado resta costo de producto registrado, comisión y gasto de envío; no es ganancia contable neta. Completa comisiones/gastos en cada pedido. Costos de producto se guardan al crear el pedido.
- Pedidos: el stock se reserva al confirmar, se devuelve al cancelar un impago. Máximo tres pedidos impagos por cuenta. No hay expiración automática, email de verificación ni recuperación de contraseña. Revisa los impagos y cancélalos manualmente. Confirma pago solo con evidencia del proveedor o banco. Los datos del cliente son privados. El seguimiento se actualiza manualmente con transportista y guía. No hay notificaciones automáticas.
- Reseñas: solo un cliente con pedido entregado puede reseñar el producto; publica desde moderación.
- Cupones: código, porcentaje, límite de usos global y vencimiento opcional. Los descuentos y precios se calculan de nuevo en el servidor. El cupón se reserva al confirmar y se devuelve si se cancela.
- Diseño: conserva la estética por defecto; edita color de fondo/texto, redondeado y URL de portada; Marca mantiene las opciones originales.

## Prueba antes de vender (sin cobrar dinero real)
1. Haz una prueba en una copia de datos/entorno de pruebas o usa un artículo temporal que no sea una oferta real. Configura un método de prueba, stock y envío de prueba; no publiques datos bancarios inventados para clientes.
2. Registra un comprador de prueba, agrega artículo, calcula envío y cupón, confirma pedido. Comprueba stock, total y visibilidad privada en Mi cuenta.
3. Cancela el pedido impago y comprueba que regresa el stock. No confirmes dinero que no recibiste en producción.
4. Comprueba cambio de estado, guía, reseñas y costos en un entorno de pruebas. Revisa que la administración pida contraseña en una ventana privada.
5. Verifica persistencia tras redesplegar el servicio y que las imágenes subidas siguen disponibles. Verifica accesibilidad móvil, HTTPS y ausencia de datos privados en /store-data.js.

## Validación realizada
Se comprueba sintaxis Python, análisis de plantillas, las 56 regiones y reglas de dirección mediante pruebas aisladas. Flask/Werkzeug no están instalados en este entorno; falta prueba HTTP completa en Railway. No se ha accedido a producción ni se ha publicado la actualización. No es una auditoría de seguridad o cumplimiento legal. Los pagos y envíos requieren configuración real antes de vender.

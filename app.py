import streamlit as st
import psycopg2
import pandas as pd
import os
from PIL import Image

st.set_page_config(page_title="Zensations CBD", layout="wide")

@st.cache_resource
def init_connection():
    return psycopg2.connect(
        host="localhost",
        database="CRUD",  
        user="postgres",             
        password="root"       
    )

conn = init_connection()
col_logo, col_titulo = st.columns([1, 8]) 

with col_logo:
    ruta_logo = "imagenes/zensations.png"
    if os.path.exists(ruta_logo):
        st.image(ruta_logo, width=80) 
    else:
        st.warning(" Logo no encontrado.")

with col_titulo:
    st.title("Panel de Administración y Ventas Zensations")

tab1, tab2, tab3, tab4 = st.tabs([
    " Ver Catálogo", 
    " Vender Producto", 
    " Historial de Ventas", 
    " Gestión de Productos"
])
with tab1:
    st.subheader("Catálogo Actual")
    
    st.markdown("##### Buscar y Filtrar")
    col_busqueda, col_filtro = st.columns(2)
    texto_busqueda = col_busqueda.text_input("Nombre del Producto:", "")
    try:
        df_categorias = pd.read_sql("SELECT nombre FROM categoria_producto", conn)
        lista_categorias = ["Todas"] + df_categorias['nombre'].tolist()
        categoria_seleccionada = col_filtro.selectbox("Filtrar por categoría:", lista_categorias)
    except:
        categoria_seleccionada = "Todas"

    st.divider() 
    query = """
        SELECT p.id_producto, p.nombre, p.descripcion, 
               p.precio, i.cantidad, img.url_imagen, c.nombre as categoria
        FROM productos p
        JOIN inventario_producto i ON p.id_inventario = i.id_inventario
        JOIN imagenes_producto img ON p.id_imagen = img.id_imagen
        JOIN categoria_producto c ON p.id_categoria = c.id_categoria
        WHERE 1=1
    """
    
    parametros = []
    
    if texto_busqueda:
        query += " AND p.nombre ILIKE %s" 
        parametros.append(f"%{texto_busqueda}%")
        
    if categoria_seleccionada != "Todas":
        query += " AND c.nombre = %s"
        parametros.append(categoria_seleccionada)
        
    query += " ORDER BY p.id_producto ASC;"
    
    try:
        df = pd.read_sql(query, conn, params=parametros)
        if df.empty:
            st.warning("No se encontraron productos que coincidan con tu búsqueda.")
        else:
            columnas = st.columns(3)
            
            for index, row in df.iterrows():
                with columnas[index % 3]:
                    with st.container(border=True):
                        
                        ruta_imagen = str(row["url_imagen"]).strip()
                        
                        try:
                            if os.path.exists(ruta_imagen):
                                imagen = Image.open(ruta_imagen)
                                st.image(imagen, use_container_width=True)
                            else:
                                ruta_alternativa = ruta_imagen.replace("\\", "/")
                                if os.path.exists(ruta_alternativa):
                                    imagen = Image.open(ruta_alternativa)
                                    st.image(imagen, use_container_width=True)
                                else:
                                    st.warning(f"No se encontró la foto en: {ruta_imagen}")
                        except Exception as e:
                            st.error("Error al procesar la imagen.")
                            
                        st.markdown(f"### {row['nombre']}")
                        st.markdown(f"**Precio:** ${row['precio']}")
                        
                    
                        st.caption(f"Categoría: {row['categoria']}")
                        
                        if row['cantidad'] > 10:
                            st.success(f"Stock: {row['cantidad']} disponibles")
                        elif row['cantidad'] > 0:
                            st.warning(f"Stock: ¡Solo quedan {row['cantidad']}!")
                        else:
                            st.error("Agotado")
                            
                        st.caption(row['descripcion'])
    except Exception as e:
        st.error(f"Error al cargar el catálogo: {e}")

with tab2:
    st.subheader(" Registrar una Venta")
    
    query_productos = """
        SELECT p.id_producto, p.nombre, p.precio, i.cantidad, p.id_inventario 
        FROM productos p
        JOIN inventario_producto i ON p.id_inventario = i.id_inventario
        WHERE i.cantidad > 0;
    """
    try:
        df_prods = pd.read_sql(query_productos, conn)
        
        if df_prods.empty:
            st.warning("No hay productos con stock disponible para vender.")
        else:
            opciones = df_prods.to_dict('records')
            
            producto_seleccionado = st.selectbox(
                "Selecciona el producto a vender:",
                options=opciones,
                format_func=lambda x: f"{x['nombre']} - ${x['precio']} (Stock: {x['cantidad']})"
            )
            
            cantidad_a_vender = st.number_input(
                "Cantidad a vender:", 
                min_value=1, 
                max_value=producto_seleccionado['cantidad'], 
                value=1,
                step=1
            )
            
            if st.button("Confirmar Venta", type="primary"):
                try:
                    cursor = conn.cursor()
                    
                    cursor.execute(
                        "UPDATE inventario_producto SET cantidad = cantidad - %s WHERE id_inventario = %s;", 
                        (cantidad_a_vender, producto_seleccionado['id_inventario'])
                    )
                    
                    cursor.execute("INSERT INTO ventas DEFAULT VALUES RETURNING id_venta;")
                    nuevo_id_venta = cursor.fetchone()[0]
                    
                    cursor.execute(
                        "INSERT INTO detalle_ventas (id_venta, id_producto, cantidad, precio_unitario) VALUES (%s, %s, %s, %s);", 
                        (nuevo_id_venta, producto_seleccionado['id_producto'], cantidad_a_vender, producto_seleccionado['precio'])
                    )
                    
                    conn.commit()
                    st.success(f"¡Venta registrada! Vendiste {cantidad_a_vender}x {producto_seleccionado['nombre']}. (ID Venta: {nuevo_id_venta})")
                    st.balloons()
                    
                except Exception as e:
                    conn.rollback()
                    st.error(f"Hubo un error al registrar la venta: {e}")
    except Exception as e:
        st.error(f"Error al cargar los productos: {e}")

with tab3:
    st.subheader(" Historial y Detalles de Ventas")
    
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(DISTINCT id_venta), COALESCE(SUM(cantidad * precio_unitario), 0) FROM detalle_ventas")
        resultado = cursor.fetchone()
        
        total_ventas = resultado[0] if resultado else 0
        ingresos_totales = resultado[1] if resultado else 0
        
        col1, col2 = st.columns(2)
        col1.metric("Total de Ventas Realizadas", f"{total_ventas} operaciones")
        col2.metric("Ingresos Totales", f"${ingresos_totales:,.2f}")
        st.divider()
        
    except Exception as e:
        st.error(f"No se pudieron cargar las métricas: {e}")

    query_ventas = """
        SELECT v.id_venta AS "ID Venta", 
               v.fecha_venta AS "Fecha y Hora", 
               p.nombre AS "Producto Vendido", 
               dv.cantidad AS "Cantidad",
               dv.precio_unitario AS "Precio Unit.",
               (dv.cantidad * dv.precio_unitario) AS "Total"
        FROM ventas v
        JOIN detalle_ventas dv ON v.id_venta = dv.id_venta
        JOIN productos p ON dv.id_producto = p.id_producto
        ORDER BY v.fecha_venta DESC;
    """
    try:
        df_ventas = pd.read_sql(query_ventas, conn)
        if df_ventas.empty:
            st.info("Aún no hay ventas registradas.")
        else:
            st.dataframe(df_ventas, use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"Error al cargar las ventas: {e}")

with tab4:
    opc_gestion = st.radio("Selecciona una acción:", ["Agregar Nuevo Producto", "Actualizar Stock", "Eliminar Producto"], horizontal=True)
    st.divider()

    # --- AGREGAR NUEVO PRODUCTO ---
    if opc_gestion == "Agregar Nuevo Producto":
        st.markdown("####  Registrar un nuevo Producto")
        with st.form("nuevo_p"):
            c1, c2 = st.columns(2)
            n_nombre = c1.text_input("Nombre del Producto:")
            n_precio = c2.number_input("Precio:", min_value=0.0, step=10.0, format="%.2f")
            n_desc = st.text_area("Descripción:")
            n_stock = st.number_input("Inventario Inicial:", min_value=0, value=50, step=1)
            
            st.markdown("**Sube una foto para el producto:**")
            nueva_imagen = st.file_uploader("Formatos permitidos: PNG, JPG, JPEG", type=['png', 'jpg', 'jpeg'])
            
            try:
                cats = pd.read_sql("SELECT id_categoria, nombre FROM categoria_producto", conn).to_dict('records')
                
                if not cats:
                    st.warning("Asegúrate de tener al menos una categoría registrada en la base de datos.")
                else:
                    n_cat = st.selectbox("Categoría:", cats, format_func=lambda x: x['nombre'])
                    
                    if st.form_submit_button("Guardar Producto"):
                        if n_nombre and n_desc and nueva_imagen:
                            try:
                                ruta_guardado = f"imagenes/{nueva_imagen.name}"
                                with open(ruta_guardado, "wb") as f:
                                    f.write(nueva_imagen.getbuffer())
                                
                                cur = conn.cursor()
                                cur.execute("INSERT INTO imagenes_producto (url_imagen) VALUES (%s) RETURNING id_imagen;", (ruta_guardado,))
                                id_img_nueva = cur.fetchone()[0]
                                
                                cur.execute("INSERT INTO inventario_producto (cantidad) VALUES (%s) RETURNING id_inventario", (n_stock,))
                                id_inv = cur.fetchone()[0]
                                
                                cur.execute(
                                    "INSERT INTO productos (nombre, descripcion, precio, id_imagen, id_categoria, id_inventario) VALUES (%s,%s,%s,%s,%s,%s)",
                                    (n_nombre, n_desc, n_precio, id_img_nueva, n_cat['id_categoria'], id_inv)
                                )
                                conn.commit()
                                st.success(f"¡El producto '{n_nombre}' y su foto se agregaron al catálogo exitosamente!")
                            except Exception as e:
                                conn.rollback()
                                st.error(f"Error al guardar el producto: {e}")
                        else:
                            st.warning("Por favor, completa el nombre, la descripción y asegúrate de subir una foto.")
            except Exception as e:
                st.error(f"Error al cargar opciones: {e}")

    # --- ACTUALIZAR STOCK ---
    elif opc_gestion == "Actualizar Stock":
        st.markdown("####  Actualizar Inventario Existente")
        query_stock = """
            SELECT p.id_producto, p.nombre, i.cantidad, p.id_inventario 
            FROM productos p
            JOIN inventario_producto i ON p.id_inventario = i.id_inventario
            ORDER BY p.nombre ASC;
        """
        try:
            df_stock = pd.read_sql(query_stock, conn)
            
            if df_stock.empty:
                st.warning("No hay productos registrados en la base de datos.")
            else:
                opciones_stock = df_stock.to_dict('records')
                
                with st.form("form_actualizar_stock"):
                    producto_a_surtir = st.selectbox(
                        "Selecciona el producto para agregar más stock:",
                        options=opciones_stock,
                        format_func=lambda x: f"{x['nombre']} (Stock actual: {x['cantidad']})"
                    )
                    
                    cantidad_a_agregar = st.number_input(
                        "¿Cuántas unidades vas a agregar?", 
                        min_value=1, 
                        value=10,
                        step=1
                    )
                    
                    btn_actualizar = st.form_submit_button("Actualizar Inventario")
                    
                    if btn_actualizar:
                        try:
                            cursor = conn.cursor()
                            cursor.execute(
                                "UPDATE inventario_producto SET cantidad = cantidad + %s WHERE id_inventario = %s;", 
                                (cantidad_a_agregar, producto_a_surtir['id_inventario'])
                            )
                            conn.commit()
                            st.success(f"¡Stock actualizado! Agregaste {cantidad_a_agregar} unidades de {producto_a_surtir['nombre']}.")
                        except Exception as e:
                            conn.rollback()
                            st.error(f"Hubo un error al actualizar el stock: {e}")
        except Exception as e:
            st.error(f"Error al cargar los productos: {e}")

    # --- ELIMINAR PRODUCTO ---
    elif opc_gestion == "Eliminar Producto":
        st.markdown("####  Eliminar Producto del Catálogo")
        try:
            df_del = pd.read_sql("SELECT id_producto, nombre, id_inventario FROM productos", conn)
            if df_del.empty:
                st.warning("No hay productos para eliminar.")
            else:
                op_d = df_del.to_dict('records')
                p_del = st.selectbox("Selecciona el producto a borrar:", op_d, format_func=lambda x: x['nombre'])
                
                st.error(" ATENCIÓN: Esta acción es permanente. Si el producto ya tiene historial de ventas, la base de datos bloqueará la eliminación por seguridad (Integridad Referencial).")
                
                if st.button("Eliminar Definitivamente"):
                    try:
                        cur = conn.cursor()
                        cur.execute("DELETE FROM productos WHERE id_producto = %s", (p_del['id_producto'],))
                        cur.execute("DELETE FROM inventario_producto WHERE id_inventario = %s", (p_del['id_inventario'],))
                        conn.commit()
                        st.success(f"El producto '{p_del['nombre']}' ha sido eliminado.")
                    except Exception as e:
                        conn.rollback()
                        st.error("No se puede eliminar: El producto está ligado a ventas pasadas. Para proteger la contabilidad de la empresa, no puedes borrar su historial.")
        except Exception as e:
            st.error(f"Error al cargar los productos: {e}")
import streamlit as st
import xml.etree.ElementTree as ET
from xml.etree.ElementTree import Element, SubElement
import io
from datetime import datetime

# ─────────────────────────────────────────────
# 1. CONFIGURACIÓN DE PÁGINA
# ─────────────────────────────────────────────
st.set_page_config(
    page_title="Conversor KYPcb → ISS",
    page_icon="⚡",
    layout="centered"
)

# ─────────────────────────────────────────────
# 2. LÓGICA DE CONVERSIÓN
# ─────────────────────────────────────────────

def round_rotation(rot_float: float) -> int:
    """
    ISS solo acepta 0, 90, 180, 270.
    Redondea cualquier ángulo decimal al múltiplo de 90 más cercano.
    """
    normalized = rot_float % 360
    candidates = [0, 90, 180, 270, 360]
    closest = min(candidates, key=lambda c: abs(normalized - c))
    return closest % 360


def parse_kypcb(file_bytes: bytes) -> dict:
    """
    Lee el contenido en bytes de un archivo .KYPcb y extrae:
      - info del board (nombre, ancho, alto)
      - lista de componentes [{ref, part, x, y, rot}, ...]
      - lista de fiduciales
    """
    root = ET.fromstring(file_bytes)  # <KYAOI>

    # ── Board ────────────────────────────────
    board_el = root.find("board")
    board = {
        "name": board_el.get("name", "UNKNOWN") if board_el is not None else "UNKNOWN",
        "w": float(board_el.get("w", "0")) if board_el is not None else 0.0,
        "h": float(board_el.get("h", "0")) if board_el is not None else 0.0,
    }

    # ── Componentes ──────────────────────────
    components = []
    for c in root.findall(".//components/component"):
        ref = c.get("name", "")
        part = c.get("part", "")
        x = float(c.get("x", "0"))
        y = float(c.get("y", "0"))
        rot = float(c.get("rot", "0"))
        if ref and part:  # ignorar entradas vacías
            components.append({
                "ref": ref,
                "part": part,
                "x": x,
                "y": y,
                "rot": rot,
                "rot_rounded": round_rotation(rot),
            })

    # ── Fiduciales ───────────────────────────
    fiducials = []
    for f in root.findall(".//fiducials/component"):
        fiducials.append({
            "name": f.get("name", ""),
            "x": float(f.get("x", "0")),
            "y": float(f.get("y", "0")),
        })

    return {
        "board": board,
        "components": components,
        "fiducials": fiducials,
    }


def build_iss_xml(data: dict) -> ET.ElementTree:
    """
    Construye el árbol XML en formato ISS/Aegis a partir de los datos
    extraídos del KYPcb.
    """
    board = data["board"]
    components = data["components"]
    fiducials = data["fiducials"]

    unique_parts = {}
    for c in components:
        if c["part"] not in unique_parts:
            unique_parts[c["part"]] = c

    now_str = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    # ── Raíz ─────────────────────────────────
    root = Element("productionProgram")

    # ── <headerData> ─────────────────────────
    hdr = SubElement(root, "headerData")
    SubElement(hdr, "targetMachine").text = "ISS"
    SubElement(hdr, "editMachine").text = "ISS"
    SubElement(hdr, "lastEdit").text = now_str
    SubElement(hdr, "lastOptimized").text = "0001-01-01T00:00:00"

    lineCfg = SubElement(hdr, "lineConfiguration")
    ln = SubElement(lineCfg, "lineName")
    ln.set("id", "0")
    ln.text = "Aegis"

    SubElement(hdr, "headPwb", {"total": "1", "completion": "0"})
    SubElement(hdr, "headPlacement", {"total": str(len(components)), "completion": "0"})
    SubElement(hdr, "headComponent", {"total": str(len(unique_parts)), "completion": "0"})

    # ── <core> ───────────────────────────────
    core = SubElement(root, "core")

    # core / pwbData
    pwbData = SubElement(core, "pwbData")
    SubElement(pwbData, "pwbId").text = board["name"]

    pwbBasic = SubElement(pwbData, "pwbBasic")
    SubElement(pwbBasic, "referenceSide").text = "FRONT"
    SubElement(pwbBasic, "transferDirection").text = "LTOR"
    SubElement(pwbBasic, "referenceType").text = "SHAPE"
    SubElement(pwbBasic, "circuitType").text = "STANDARD"
    SubElement(pwbBasic, "bocMarkSelect").text = "ALL"
    SubElement(pwbBasic, "markRecognition").text = "GRAYSCALE"
    SubElement(pwbBasic, "badMarkType").text = "STANDARD"
    SubElement(pwbBasic, "badMarkRecognition").text = "POSITIVE"

    pwbCfg = SubElement(pwbData, "pwbConfiguration")
    SubElement(pwbCfg, "outline", {"x": f"{board['w']:.4f}", "y": f"{board['h']:.4f}"})
    SubElement(pwbCfg, "pwbThick", {"thick": "1.6"})
    SubElement(pwbCfg, "backHeight", {"height": "37.0"})
    SubElement(pwbCfg, "pwbHeight", {"height": "0"})

    circuitCfgData = SubElement(pwbData, "circuitConfigurationData")
    for idx, (use, cid, boc) in enumerate([("USE", "A", "NOUSE"), ("NOUSE", "B", "NOUSE")]):
        cc = SubElement(circuitCfgData, "circuitConfiguration", {"index": str(idx)})
        SubElement(cc, "circuitUse").text = use
        SubElement(cc, "circuitId").text = cid
        SubElement(cc, "circuitConfiguration").text = "SINGLE"
        SubElement(cc, "bocMarkType").text = boc
        SubElement(cc, "circuitOutline", {"x": "0", "y": "0"})
        SubElement(cc, "referencePosition")

    # core / placementData
    placementData = SubElement(core, "placementData")
    for i, c in enumerate(components):
        pl = SubElement(placementData, "placement", {"index": str(i)})
        SubElement(pl, "placementId").text = c["ref"]
        SubElement(pl, "baseCircuitId").text = "A"
        SubElement(pl, "componentName").text = c["part"]
        SubElement(pl, "placementPosition", {
            "x": f"{c['x']:.7f}".rstrip("0").rstrip("."),
            "y": f"{c['y']:.7f}".rstrip("0").rstrip("."),
            "rangeOver": "False",
        })
        SubElement(pl, "placementAngle", {"angle": str(c["rot_rounded"])})
        attr = SubElement(pl, "attribute")
        SubElement(attr, "skip", {"placement": "NO", "adhesive": "YES"})

    # core / componentData
    componentData = SubElement(core, "componentData")
    for i, (part_name, _) in enumerate(unique_parts.items()):
        comp = SubElement(componentData, "component", {"index": str(i)})
        cb = SubElement(comp, "componentBasic")
        SubElement(cb, "componentName").text = part_name
        SubElement(cb, "comment").text = ""
        SubElement(cb, "componentSize", {"witdh": "0", "length": "0", "height": "0"})
        SubElement(cb, "connecterHeight", {"height": "0"})

        li = SubElement(comp, "leadInformation")
        SubElement(li, "leadPitch").text = "0"
        for side in ("bottom", "top", "right", "left"):
            s = SubElement(li, side)
            SubElement(s, "leadSize")
            SubElement(s, "leadLackedData")

    # ── <model> ──────────────────────────────
    model = SubElement(root, "model")

    m_pwbData = SubElement(model, "pwbData")
    SubElement(m_pwbData, "pwbId").text = board["name"]

    m_pwbBasic = SubElement(m_pwbData, "pwbBasic")
    SubElement(m_pwbBasic, "pwbMaterial").text = ""
    SubElement(m_pwbBasic, "vacuumTable").text = ""
    SubElement(m_pwbBasic, "traceability").text = ""

    m_pwbCfg = SubElement(m_pwbData, "pwbConfiguration")
    SubElement(m_pwbCfg, "pwbLayoutOffset", {"x": "0", "y": "0"})
    SubElement(m_pwbCfg, "referencePosition", {"x": "0", "y": "0"})
    SubElement(m_pwbCfg, "clampOffset", {"y": "0"})

    m_circuitCfgData = SubElement(m_pwbData, "circuitConfigurationData")
    for idx, cid in enumerate(["A", "B"]):
        mcc = SubElement(m_circuitCfgData, "circuitConfiguration", {"index": str(idx)})
        SubElement(mcc, "circuitId").text = cid
        SubElement(mcc, "circuitLayoutOffset", {"x": "0", "y": "0"})

    m_placementData = SubElement(model, "placementData")
    for i, c in enumerate(components):
        mpl = SubElement(m_placementData, "placement", {"index": str(i)})
        SubElement(mpl, "placementId").text = c["ref"]
        m_attr = SubElement(mpl, "attribute")
        SubElement(m_attr, "action", {"placement": "PLACE", "adhesive": "NOADHESIVE"})

    m_componentData = SubElement(model, "componentData")
    for i, part_name in enumerate(unique_parts.keys()):
        mcomp = SubElement(m_componentData, "component", {"index": str(i)})
        mcb = SubElement(mcomp, "componentBasic")
        SubElement(mcb, "componentName").text = part_name
        SubElement(mcb, "componentType").text = ""

        mpkg = SubElement(mcomp, "packageData")
        SubElement(mpkg, "package").text = "Tape"

        mcenter = SubElement(mcomp, "centering")
        mqfn = SubElement(mcenter, "qfndata")
        SubElement(mqfn, "baseStyle")
        SubElement(mqfn, "landShape")
        mbga = SubElement(mcenter, "bgadata")
        SubElement(mbga, "baseStyle")
        SubElement(mbga, "ballPattern")
        SubElement(mbga, "UserPatternName")
        SubElement(mbga, "peripheral")

        SubElement(mcomp, "deliveryDate")

    SubElement(model, "userBallPatternData")

    # ── <machine> ────────────────────────────
    machine = SubElement(root, "machine")
    bocMarkData = SubElement(machine, "bocMarkData")
    circuitDataEl = SubElement(bocMarkData, "circuitData", {"index": "0"})
    bocMark = SubElement(circuitDataEl, "bocMark", {"no": "0"})
    SubElement(bocMark, "markType").text = "NOUSE"
    SubElement(bocMark, "markName").text = "#"
    SubElement(bocMark, "solderType").text = "standard"
    SubElement(bocMark, "effectiveCount", {"count": "2"})
    fidData = SubElement(bocMark, "fiducialMarkData")

    fid_list = fiducials[:3] if fiducials else [{"name": f"Mark{i+1}", "x": 0, "y": 0} for i in range(3)]
    while len(fid_list) < 3:
        fid_list.append({"name": f"Mark{len(fid_list)+1}", "x": 0, "y": 0})

    for idx, fid in enumerate(fid_list):
        fm = SubElement(fidData, "fiducialMark", {"index": str(idx)})
        SubElement(fm, "markName").text = fid.get("name", f"Mark{idx+1}")
        SubElement(fm, "markPosition")

    return ET.ElementTree(root)


def convert_to_iss_string(tree: ET.ElementTree) -> str:
    """
    Serializa el árbol XML a una cadena de texto de una sola línea
    mantenimiento el formato original de los archivos .iss.
    """
    try:
        ET.indent(tree, space="")
    except AttributeError:
        pass  # Soporte para versiones antiguas de Python

    buf = io.BytesIO()
    tree.write(buf, encoding="utf-8", xml_declaration=True)
    content = buf.getvalue().decode("utf-8")
    return content.replace("\n", "").replace("\r", "")


# ─────────────────────────────────────────────
# 3. INTERFAZ EN STREAMLIT
# ─────────────────────────────────────────────

st.title("⚡ Conversor KYPcb → ISS")
st.caption("Convierte archivos de inspección KohYoung AOI (.KYPcb) a programas de colocación ISS/Aegis (.iss)")

uploaded_file = st.file_uploader(
    "Selecciona un archivo .KYPcb", 
    type=["KYPcb", "kypcb", "xml"],
    help="Sube aquí el archivo XML de KohYoung"
)

if uploaded_file is not None:
    try:
        file_bytes = uploaded_file.read()
        
        # Parsear archivo
        data = parse_kypcb(file_bytes)
        board = data["board"]
        comps = data["components"]
        fiducials = data["fiducials"]

        # Construir XML ISS
        tree = build_iss_xml(data)
        iss_string = convert_to_iss_string(tree)
        output_bytes = iss_string.encode("utf-8")
        
        # Calcular estadísticas
        non_orthogonal = [c for c in comps if c["rot"] != c["rot_rounded"]]
        unique_parts_count = len({c["part"] for c in comps})
        size_kb = len(output_bytes) / 1024

        st.success(f"PCB procesada correctamente: **{board['name']}** ({board['w']} × {board['h']} mm)")

        # Mostrar métricas
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Placements", len(comps))
        col2.metric("Partes Únicas", unique_parts_count)
        col3.metric("Rot. Ajustadas", len(non_orthogonal))
        col4.metric("Tamaño ISS", f"{size_kb:.1f} KB")

        # Advertencias si existen ángulos no ortogonales
        if non_orthogonal:
            with st.expander(f"⚠️ Advertencia: {len(non_orthogonal)} rotaciones fueron redondeadas a múltiplos de 90°"):
                st.write("ISS solo acepta ángulos de 0°, 90°, 180° y 270°. Se realizaron los siguientes ajustes:")
                for c in non_orthogonal[:20]:
                    st.write(f"- **{c['ref']}**: {c['rot']}° → {c['rot_rounded']}°")
                if len(non_orthogonal) > 20:
                    st.caption(f"… y {len(non_orthogonal) - 20} componentes más.")

        # Nombre para descarga
        default_out_name = uploaded_file.name.rsplit('.', 1)[0] + ".iss"

        st.divider()

        # Botón de Descarga
        st.download_button(
            label="💾 Descargar archivo .iss",
            data=output_bytes,
            file_name=default_out_name,
            mime="text/plain",
            type="primary",
            use_container_width=True
        )

    except ET.ParseError as e:
        st.error(f"❌ Error al leer el archivo XML: {e}")
    except Exception as e:
        st.error(f"❌ Error inesperado durante la conversión: {e}")
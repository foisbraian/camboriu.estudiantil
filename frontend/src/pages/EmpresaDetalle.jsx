import { useEffect, useState, useCallback, useRef } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api from "../api";
import * as XLSX from "xlsx";
import ModalLinksPersonalizados from "../components/ModalLinksPersonalizados";

const parseISODate = (value) => {
  if (!value) return null;
  const [y, m, d] = value.split("-").map(Number);
  if (!y || !m || !d) return null;
  return new Date(y, m - 1, d);
};

const formatISODate = (date) => {
  if (!date) return "";
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
};

const formatHumanDate = (date) => {
  if (!date) return "Seleccionar";
  return date.toLocaleDateString("es-AR", { day: "2-digit", month: "short" }).replace(".", "");
};

const addMonths = (date, count) => {
  const d = new Date(date.getFullYear(), date.getMonth() + count, 1);
  return d;
};

const startOfCalendar = (date) => {
  const first = new Date(date.getFullYear(), date.getMonth(), 1);
  const weekday = (first.getDay() + 6) % 7; // lunes como inicio
  first.setDate(first.getDate() - weekday);
  return first;
};

const buildCalendarGrid = (date) => {
  const start = startOfCalendar(date);
  return Array.from({ length: 42 }, (_, idx) => {
    const d = new Date(start);
    d.setDate(start.getDate() + idx);
    return d;
  });
};

const isSameDay = (a, b) => {
  if (!a || !b) return false;
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
};

const isBetween = (target, start, end) => {
  if (!start || !end) return false;
  return target > start && target < end;
};

const DateRangeField = ({
  label = "Fechas",
  start,
  end,
  onStartChange,
  onEndChange,
  compact = false
}) => {
  const containerRef = useRef(null);
  const [isOpen, setIsOpen] = useState(false);
  const [visibleMonth, setVisibleMonth] = useState(() => parseISODate(start) || parseISODate(end) || new Date());
  const [tempRange, setTempRange] = useState({ start: parseISODate(start), end: parseISODate(end) });

  useEffect(() => {
    if (!isOpen) return;
    const handleClickOutside = (event) => {
      if (!containerRef.current) return;
      if (!containerRef.current.contains(event.target)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [isOpen]);

  useEffect(() => {
    if (isOpen) return;
    setTempRange({ start: parseISODate(start), end: parseISODate(end) });
    const newBase = parseISODate(start) || parseISODate(end);
    if (newBase) {
      setVisibleMonth(newBase);
    }
  }, [start, end, isOpen]);

  const handleDayClick = (day) => {
    const dayDate = new Date(day.getFullYear(), day.getMonth(), day.getDate());
    let newRange;
    if (!tempRange.start || (tempRange.start && tempRange.end)) {
      newRange = { start: dayDate, end: null };
    } else if (dayDate < tempRange.start) {
      newRange = { start: dayDate, end: tempRange.start };
    } else {
      newRange = { start: tempRange.start, end: dayDate };
    }
    setTempRange(newRange);
    onStartChange(formatISODate(newRange.start));
    onEndChange(formatISODate(newRange.end || ""));
  };

  const clearRange = () => {
    setTempRange({ start: null, end: null });
    onStartChange("");
    onEndChange("");
  };

  const openPicker = () => {
    setTempRange({ start: parseISODate(start), end: parseISODate(end) });
    setVisibleMonth(parseISODate(start) || parseISODate(end) || new Date());
    setIsOpen(true);
  };

  const monthsToRender = [0, 1].map((offset) => addMonths(visibleMonth, offset));

  const summaryStyle = {
    fontSize: compact ? "0.9rem" : "1rem",
    color: "rgba(248,250,252,0.95)",
    fontWeight: 600
  };

  return (
    <div style={{ width: "100%", position: "relative" }} ref={containerRef}>
      <label style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>{label}</label>
      <button
        type="button"
        onClick={openPicker}
        style={{
          width: "100%",
          borderRadius: 16,
          border: "1px solid #e2e8f0",
          background: "linear-gradient(135deg, rgba(15,23,42,0.9), rgba(30,58,138,0.9))",
          color: "white",
          padding: compact ? "12px 16px" : "16px 22px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          cursor: "pointer",
          boxShadow: "0 18px 30px rgba(15, 23, 42, 0.25)",
          gap: 18,
          textAlign: "left"
        }}
      >
        <div style={{ flex: 1 }}>
          <div style={{ fontSize: "0.7rem", letterSpacing: "0.1em", textTransform: "uppercase", color: "rgba(248,250,252,0.7)", marginBottom: 2 }}>
            Entrada
          </div>
          <div style={summaryStyle}>{formatHumanDate(parseISODate(start))}</div>
        </div>
        <div style={{ width: 32, height: 2, background: "rgba(248,250,252,0.4)", borderRadius: 999 }}></div>
        <div style={{ flex: 1, textAlign: "right" }}>
          <div style={{ fontSize: "0.7rem", letterSpacing: "0.1em", textTransform: "uppercase", color: "rgba(248,250,252,0.7)", marginBottom: 2 }}>
            Salida
          </div>
          <div style={{ ...summaryStyle, textAlign: "right" }}>{formatHumanDate(parseISODate(end))}</div>
        </div>
      </button>

      {isOpen && (
        <div
          style={{
            position: "absolute",
            zIndex: 20,
            top: "calc(100% + 8px)",
            left: 0,
            right: 0,
            background: "white",
            borderRadius: 20,
            boxShadow: "0 30px 60px rgba(15,23,42,0.2)",
            padding: 20
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
            <button
              type="button"
              onClick={() => setVisibleMonth(addMonths(visibleMonth, -1))}
              style={{
                border: "none",
                background: "rgba(15,23,42,0.05)",
                width: 36,
                height: 36,
                borderRadius: 12,
                cursor: "pointer"
              }}
            >
              ‹
            </button>
            <span style={{ fontWeight: 700, color: "#0f172a" }}>Seleccioná tu estadía</span>
            <button
              type="button"
              onClick={() => setVisibleMonth(addMonths(visibleMonth, 1))}
              style={{
                border: "none",
                background: "rgba(15,23,42,0.05)",
                width: 36,
                height: 36,
                borderRadius: 12,
                cursor: "pointer"
              }}
            >
              ›
            </button>
          </div>

          <div style={{ display: "flex", gap: 20, flexWrap: "wrap" }}>
            {monthsToRender.map((monthDate) => {
              const grid = buildCalendarGrid(monthDate);
              const label = monthDate.toLocaleDateString("es-AR", { month: "long", year: "numeric" });
              return (
                <div key={label} style={{ flex: "1 1 260px" }}>
                  <div style={{ textTransform: "capitalize", fontWeight: 700, color: "#0f172a", marginBottom: 8 }}>{label}</div>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 4, fontSize: "0.75rem", color: "#94a3b8", marginBottom: 6 }}>
                    {["Lu", "Ma", "Mi", "Ju", "Vi", "Sa", "Do"].map((day) => (
                      <div key={day} style={{ textAlign: "center" }}>{day}</div>
                    ))}
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 1fr)", gap: 4 }}>
                    {grid.map((day) => {
                      const isCurrentMonth = day.getMonth() === monthDate.getMonth();
                      const selectedStart = tempRange.start && isSameDay(day, tempRange.start);
                      const selectedEnd = tempRange.end && isSameDay(day, tempRange.end);
                      const inRange = isBetween(day, tempRange.start, tempRange.end);
                      return (
                        <button
                          key={day.getTime()}
                          type="button"
                          onClick={() => handleDayClick(day)}
                          style={{
                            height: 40,
                            borderRadius: selectedStart || selectedEnd ? 12 : 8,
                            border: "none",
                            cursor: "pointer",
                            fontWeight: selectedStart || selectedEnd ? 700 : 500,
                            background: selectedStart || selectedEnd
                              ? "linear-gradient(135deg, #2563eb, #ec4899)"
                              : inRange
                                ? "rgba(37,99,235,0.1)"
                                : "transparent",
                            color: selectedStart || selectedEnd
                              ? "white"
                              : isCurrentMonth
                                ? "#0f172a"
                                : "#cbd5f5"
                          }}
                        >
                          {day.getDate()}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", marginTop: 20 }}>
            <button
              type="button"
              onClick={clearRange}
              style={{
                border: "none",
                background: "transparent",
                color: "#ef4444",
                fontWeight: 600,
                cursor: "pointer"
              }}
            >
              Limpiar
            </button>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              style={{
                border: "none",
                background: "linear-gradient(135deg, #2563eb, #ec4899)",
                color: "white",
                padding: "10px 28px",
                borderRadius: 999,
                cursor: "pointer",
                fontWeight: 700
              }}
            >
              Cerrar
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default function EmpresaDetalle() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [empresa, setEmpresa] = useState(null);
  const [grupos, setGrupos] = useState([]);
  const [empresaNombre, setEmpresaNombre] = useState("");
  const [empresaNumeroContacto, setEmpresaNumeroContacto] = useState("");
  const [editandoEmpresa, setEditandoEmpresa] = useState(false);
  const [empresaError, setEmpresaError] = useState("");
  const [horariosPersonalizados, setHorariosPersonalizados] = useState([]);
  const [modalLinksOpen, setModalLinksOpen] = useState(false);
  const [cantLinksPersonalizados, setCantLinksPersonalizados] = useState(0);

  const [form, setForm] = useState({
    nombre: "",
    cantidad_estudiantes: 0,
    cantidad_padres: 0,
    cantidad_guias: 0,
    fecha_entrada: "",
    fecha_salida: "",
    discos_compradas: 0,
    discos_opcionales: 0,
    disco_opcional_estudiantes: "",
    disco_opcional_padres: "",
    disco_opcional_guias: "",
    permite_alcohol: false,
    es_mix_grupo: false,
    parque_acceso: false,
    parque_con_comida: false,
    campamento_acceso: false,
    campamento_con_comida: false,
    zacarias_acceso: false,
    zacarias_con_comida: false,
    zacarias_ultimo_dia: false,
    pool_acceso: false,
    pool_con_comida: false,
    cena_velas: false,
    bar_hielo: false,
    surf_acceso: false,
    unipraias_acceso: false,
    beto_acceso: false,
    barco_acceso: false,
    cristo_acceso: false,
    quinta_comida_acceso: false,
    multiparque_acceso: false,
    parador_acceso: false,
    cantidad_celiacos: 0,
    restricciones_alimentarias: "",
    notas_quinta_comida: "",
    contacto_grupo: "",
  });

  const [editingGroup, setEditingGroup] = useState(null);

  // Form State for EDITING (separate from creation form to avoid conflicts)
  const [editForm, setEditForm] = useState({
    nombre: "",
    cantidad_estudiantes: 0,
    cantidad_padres: 0,
    cantidad_guias: 0,
    fecha_entrada: "",
    fecha_salida: "",
    discos_compradas: 0,
    discos_opcionales: 0,
    disco_opcional_estudiantes: "",
    disco_opcional_padres: "",
    disco_opcional_guias: "",
    permite_alcohol: false,
    es_mix_grupo: false,
    parque_acceso: false,
    parque_con_comida: false,
    campamento_acceso: false,
    campamento_con_comida: false,
    zacarias_acceso: false,
    zacarias_con_comida: false,
    zacarias_ultimo_dia: false,
    pool_acceso: false,
    pool_con_comida: false,
    cena_velas: false,
    bar_hielo: false,
    surf_acceso: false,
    unipraias_acceso: false,
    beto_acceso: false,
    barco_acceso: false,
    cristo_acceso: false,
    quinta_comida_acceso: false,
    multiparque_acceso: false,
    parador_acceso: false,
    cantidad_celiacos: 0,
    restricciones_alimentarias: "",
    notas_quinta_comida: "",
    contacto_grupo: "",
  });


  const cargar = useCallback(async () => {
    const e = await api.get(`/empresas/${id}`);
    setEmpresa(e.data);
    setEmpresaNombre(e.data.nombre || "");
    setEmpresaNumeroContacto(e.data.numero_contacto || "");
    const g = await api.get(`/grupos/empresa/${id}`);
    setGrupos(g.data);
    // Cargar horarios personalizados de esta empresa
    try {
      const h = await api.get(`/calendario/empresa/${id}/horarios`);
      setHorariosPersonalizados(h.data || []);
    } catch (_) {
      setHorariosPersonalizados([]);
    }

    // Cargar cantidad de links personalizados
    try {
      const lp = await api.get(`/links-personalizados?empresa_id=${id}`);
      setCantLinksPersonalizados(lp.data?.length || 0);
    } catch (_) {
      setCantLinksPersonalizados(0);
    }
  }, [id]);

  useEffect(() => {
    cargar();
  }, [cargar]);

  function set(k, v) {
    setForm(prev => ({ ...prev, [k]: v }));
  }

  function setEdit(k, v) {
    setEditForm(prev => ({ ...prev, [k]: v }));
  }

  async function crearGrupo(e) {
    e.preventDefault();


    if (form.fecha_entrada && form.fecha_salida && form.fecha_salida <= form.fecha_entrada) {
      alert("❌ Error: La fecha de salida debe ser posterior a la fecha de entrada.");
      return;
    }

    const parseOptInt = (v) => (v === "" || v === null || v === undefined ? null : parseInt(v, 10));
    const hasOpc = Number(form.discos_opcionales || 0) > 0;
    const hasOpcDesglose = hasOpc && (form.disco_opcional_estudiantes !== "" || form.disco_opcional_padres !== "" || form.disco_opcional_guias !== "");

    await api.post("/grupos", {
      ...form,
      cantidad_celiacos: parseInt(form.cantidad_celiacos || 0, 10) || 0,
      restricciones_alimentarias: form.restricciones_alimentarias?.trim() || null,
      notas_quinta_comida: form.notas_quinta_comida?.trim() || null,
      contacto_grupo: form.contacto_grupo?.trim() || null,
      disco_opcional_estudiantes: hasOpcDesglose ? (parseOptInt(form.disco_opcional_estudiantes) ?? 0) : null,
      disco_opcional_padres: hasOpcDesglose ? (parseOptInt(form.disco_opcional_padres) ?? 0) : null,
      disco_opcional_guias: hasOpcDesglose ? (parseOptInt(form.disco_opcional_guias) ?? 0) : null,
      empresa_id: id,
    });

    alert("Grupo creado");
    setForm({
      nombre: "",
      cantidad_estudiantes: 0,
      cantidad_padres: 0,
      cantidad_guias: 0,
      fecha_entrada: "",
      fecha_salida: "",
      discos_compradas: 0,
      discos_opcionales: 0,
      disco_opcional_estudiantes: "",
      disco_opcional_padres: "",
      disco_opcional_guias: "",
      permite_alcohol: false,
      es_mix_grupo: false,
      parque_acceso: false,
      parque_con_comida: false,
      campamento_acceso: false,
      campamento_con_comida: false,
      zacarias_acceso: false,
      zacarias_con_comida: false,
      zacarias_ultimo_dia: false,
      pool_acceso: false,
      pool_con_comida: false,
      cena_velas: false,
      bar_hielo: false,
      surf_acceso: false,
      unipraias_acceso: false,
      beto_acceso: false,
      barco_acceso: false,
      cristo_acceso: false,
      quinta_comida_acceso: false,
      multiparque_acceso: false,
      parador_acceso: false,
      cantidad_celiacos: 0,
      restricciones_alimentarias: "",
      notas_quinta_comida: "",
      contacto_grupo: "",
    });

    cargar();
  }

  function handleEditClick(g) {
    setEditingGroup(g);
    setEditForm({
      nombre: g.nombre,
      cantidad_estudiantes: g.cantidad_estudiantes,
      cantidad_padres: g.cantidad_padres,
      cantidad_guias: g.cantidad_guias,
      fecha_entrada: g.fecha_entrada,
      fecha_salida: g.fecha_salida,
      discos_compradas: g.discos_compradas,
      discos_opcionales: g.discos_opcionales || 0,
      disco_opcional_estudiantes: g.disco_opcional_estudiantes ?? "",
      disco_opcional_padres: g.disco_opcional_padres ?? "",
      disco_opcional_guias: g.disco_opcional_guias ?? "",
      permite_alcohol: g.permite_alcohol,
      es_mix_grupo: g.es_mix_grupo || false,
      parque_acceso: g.parque_acceso,
      parque_con_comida: g.parque_con_comida,
      campamento_acceso: g.campamento_acceso || false,
      campamento_con_comida: g.campamento_con_comida || false,
      zacarias_acceso: g.zacarias_acceso || false,
      zacarias_con_comida: g.zacarias_con_comida || false,
      zacarias_ultimo_dia: g.zacarias_ultimo_dia || false,
      pool_acceso: g.pool_acceso,
      pool_con_comida: g.pool_con_comida,
      cena_velas: g.cena_velas,
      bar_hielo: g.bar_hielo,
      surf_acceso: g.surf_acceso || false,
      unipraias_acceso: g.unipraias_acceso || false,
      beto_acceso: g.beto_acceso || false,
      barco_acceso: g.barco_acceso || false,
      cristo_acceso: g.cristo_acceso || false,
      quinta_comida_acceso: g.quinta_comida_acceso || false,
      multiparque_acceso: g.multiparque_acceso || false,
      parador_acceso: g.parador_acceso || false,
      cantidad_celiacos: g.cantidad_celiacos ?? 0,
      restricciones_alimentarias: g.restricciones_alimentarias || "",
      notas_quinta_comida: g.notas_quinta_comida || "",
      contacto_grupo: g.contacto_grupo || "",
    });
  }

  async function guardarEdicion(e) {
    e.preventDefault();

    if (editForm.fecha_entrada && editForm.fecha_salida && editForm.fecha_salida <= editForm.fecha_entrada) {
      alert("❌ Error: La fecha de salida debe ser posterior a la fecha de entrada.");
      return;
    }

    try {
      const parseOptInt = (v) => (v === "" || v === null || v === undefined ? null : parseInt(v, 10));
      const hasOpc = Number(editForm.discos_opcionales || 0) > 0;
      const hasOpcDesglose = hasOpc && (editForm.disco_opcional_estudiantes !== "" || editForm.disco_opcional_padres !== "" || editForm.disco_opcional_guias !== "");
      await api.put(`/grupos/${editingGroup.id}`, {
        ...editForm,
        cantidad_celiacos: parseInt(editForm.cantidad_celiacos || 0, 10) || 0,
        restricciones_alimentarias: editForm.restricciones_alimentarias?.trim() || null,
        notas_quinta_comida: editForm.notas_quinta_comida?.trim() || null,
        contacto_grupo: editForm.contacto_grupo?.trim() || null,
        disco_opcional_estudiantes: hasOpcDesglose ? (parseOptInt(editForm.disco_opcional_estudiantes) ?? 0) : null,
        disco_opcional_padres: hasOpcDesglose ? (parseOptInt(editForm.disco_opcional_padres) ?? 0) : null,
        disco_opcional_guias: hasOpcDesglose ? (parseOptInt(editForm.disco_opcional_guias) ?? 0) : null,
        empresa_id: id
      });
      alert("Grupo actualizado");
      setEditingGroup(null);
      cargar();
    } catch (error) {
      alert("Error al actualizar");
    }
  }

  async function eliminarGrupo(grupoId) {
    if (!window.confirm("¿Estás seguro de eliminar este grupo? Se borrarán también sus vouchers y asignaciones relacionadas.")) return;
    try {
      await api.delete(`/grupos/${grupoId}`);
      alert("Grupo eliminado");
      cargar();
    } catch (error) {
      alert("Error al eliminar el grupo");
    }
  }

  async function guardarEmpresa(e) {
    e.preventDefault();
    setEmpresaError("");

    if (!empresaNombre.trim()) {
      setEmpresaError("El nombre no puede estar vacío");
      return;
    }

    try {
      const res = await api.put(`/empresas/${id}`, { nombre: empresaNombre, numero_contacto: empresaNumeroContacto });
      setEmpresa(res.data);
      setEditandoEmpresa(false);
      alert("Empresa actualizada");
    } catch (error) {
      setEmpresaError(error.response?.data?.detail || "Error al actualizar la empresa");
    }
  }

  function cancelarEdicionEmpresa() {
    setEmpresaNombre(empresa?.nombre || "");
    setEmpresaNumeroContacto(empresa?.numero_contacto || "");
    setEditandoEmpresa(false);
    setEmpresaError("");
  }

  async function eliminarEmpresa() {
    const mensaje = "¿Eliminar empresa? Se borrarán grupos, asignaciones, vouchers, pagos, reservas y eventos privados relacionados.";
    if (!window.confirm(mensaje)) return;
    try {
      await api.delete(`/empresas/${id}`);
      alert("Empresa eliminada");
      navigate("/empresas");
    } catch (error) {
      alert(error.response?.data?.detail || "Error al eliminar la empresa");
    }
  }

  const descargarExcelGrupos = () => {
    if (grupos.length === 0) {
      alert("No hay grupos para descargar.");
      return;
    }

    const data = grupos.map(g => ({
      "Nombre del Grupo": g.nombre,
      "Estudiantes": g.cantidad_estudiantes,
      "Padres": g.cantidad_padres,
      "Guías": g.cantidad_guias,
      "Total PAX": g.cantidad_pax || (parseInt(g.cantidad_estudiantes||0) + parseInt(g.cantidad_padres||0) + parseInt(g.cantidad_guias||0)),
      "Fecha Entrada": g.fecha_entrada || "No especificada",
      "Fecha Salida": g.fecha_salida || "No especificada",
      "Discos Compradas": g.discos_compradas,
      "Discos Opcionales": g.discos_opcionales || 0,
      "Permite Alcohol": g.es_mix_grupo ? "Mix (Pulsera)" : (g.permite_alcohol ? "Sí" : "No"),
      "Parque Acceso": g.parque_acceso ? "Sí" : "No",
      "Parque c/Comida": g.parque_con_comida ? "Sí" : "No",
      "Campamento Acceso": g.campamento_acceso ? "Sí" : "No",
      "Campamento c/Comida": g.campamento_con_comida ? "Sí" : "No",
      "Zacarias Acceso": g.zacarias_acceso ? "Sí" : "No",
      "Zacarias c/Comida": g.zacarias_con_comida ? "Sí" : "No",
      "Zacarias Ultimo Dia": g.zacarias_ultimo_dia ? "Sí" : "No",
      "Pool Acceso": g.pool_acceso ? "Sí" : "No",
      "Pool c/Comida": g.pool_con_comida ? "Sí" : "No",
      "Cena Velas": g.cena_velas ? "Sí" : "No",
      "Bar Hielo": g.bar_hielo ? "Sí" : "No",
      "Surf": g.surf_acceso ? "Sí" : "No",
      "Unipraias": g.unipraias_acceso ? "Sí" : "No",
      "Beto Carrero": g.beto_acceso ? "Sí" : "No",
      "Barco Pirata": g.barco_acceso ? "Sí" : "No",
      "Cristo Luz": g.cristo_acceso ? "Sí" : "No",
      "Quinta Comida": g.quinta_comida_acceso ? "Sí" : "No",
      "Multiparque": g.multiparque_acceso ? "Sí" : "No",
      "Parador": g.parador_acceso ? "Sí" : "No"
    }));

    const worksheet = XLSX.utils.json_to_sheet(data);
    const workbook = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(workbook, worksheet, "Grupos");
    
    const fileName = `Grupos_${empresaNombre || "Empresa"}.xlsx`;
    XLSX.writeFile(workbook, fileName);
  };

  const fileInputRef = useRef(null);

  const handleUploadExcel = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await api.post(`/grupos/empresa/${id}/upload`, formData, {
        headers: { "Content-Type": "multipart/form-data" }
      });
      alert(`Se han cargado ${res.data.created} grupos exitosamente.`);
      cargar();
    } catch (error) {
      console.error(error);
      alert(error.response?.data?.detail || "Error al subir el archivo Excel");
    } finally {
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const descargarPlantilla = () => {
    const templateData = [{
      "Nombre": "Ejemplo Grupo 1",
      "PAX": 45,
      "Fecha Entrada": "2026-12-01",
      "Fecha Salida": "2026-12-07",
      "Discos": 3,
      "Campamento Acceso": "Si",
      "Campamento Con Comida": "Si",
      "Zacarias Acceso": "Si",
      "Zacarias Con Comida": "No",
      "Pool Acceso": "No",
      "Pool Con Comida": "No",
      "Permite Alcohol": "Si",
      "Mix": "No",
      "Parque Acceso": "No",
      "Parque Con Comida": "No"
    }];

    const worksheet = XLSX.utils.json_to_sheet(templateData);
    const workbook = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(workbook, worksheet, "Plantilla");
    XLSX.writeFile(workbook, "Plantilla_Grupos.xlsx");
  };

  if (!empresa) return <p>Cargando...</p>;

  const originUrl = window.location.origin.includes("localhost")
    ? "https://camboriu-estudiantil-front.vercel.app"
    : window.location.origin;

  return (
    <div style={{ padding: 20, maxWidth: 900 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
        <div style={{ flex: 1, minWidth: 220 }}>
          {!editandoEmpresa ? (
            <div>
              <h2 style={{ margin: 0 }}>{empresa.nombre}</h2>
              {empresa.numero_contacto && <p style={{ margin: "4px 0 0 0", color: "#666" }}>📞 {empresa.numero_contacto}</p>}
              
              {empresa.codigo_acceso && (
                <div style={{ marginTop: 12, display: "flex", gap: 12, flexWrap: "wrap" }}>
                  <div style={{ padding: "8px 12px", background: "#f0f9ff", borderRadius: 8, border: "1px solid #bae6fd", display: "inline-block" }}>
                    <p style={{ margin: 0, fontSize: "0.85rem", color: "#0369a1", fontWeight: 600, marginBottom: 4 }}>🔗 Link público de Vouchers</p>
                    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                      <a 
                        href={`/vouchers/${empresa.codigo_acceso}`} 
                        target="_blank" 
                        rel="noreferrer" 
                        style={{ color: "#0284c7", fontSize: "0.9rem", textDecoration: "none" }}
                      >
                        {originUrl}/vouchers/{empresa.codigo_acceso}
                      </a>
                      <button 
                        type="button"
                        onClick={() => navigator.clipboard.writeText(`${originUrl}/vouchers/${empresa.codigo_acceso}`).then(() => alert("¡Link de vouchers copiado!"))}
                        style={{ background: "#0ea5e9", color: "white", border: "none", padding: "4px 8px", borderRadius: 4, cursor: "pointer", fontSize: "0.8rem", fontWeight: "bold" }}
                      >
                        Copiar
                      </button>
                    </div>
                  </div>

                  <div style={{ padding: "8px 12px", background: "#f0fdf4", borderRadius: 8, border: "1px solid #bbf7d0", display: "inline-block" }}>
                    <p style={{ margin: 0, fontSize: "0.85rem", color: "#166534", fontWeight: 600, marginBottom: 4 }}>🏢 Portal de la Empresa</p>
                    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                      <a 
                        href={`/portal/${empresa.codigo_acceso}`} 
                        target="_blank" 
                        rel="noreferrer" 
                        style={{ color: "#15803d", fontSize: "0.9rem", textDecoration: "none" }}
                      >
                        {originUrl}/portal/{empresa.codigo_acceso}
                      </a>
                      <button 
                        type="button"
                        onClick={() => navigator.clipboard.writeText(`${originUrl}/portal/${empresa.codigo_acceso}`).then(() => alert("¡Link del portal copiado!"))}
                        style={{ background: "#22c55e", color: "white", border: "none", padding: "4px 8px", borderRadius: 4, cursor: "pointer", fontSize: "0.8rem", fontWeight: "bold" }}
                      >
                        Copiar
                      </button>
                    </div>
                  </div>

                  <div style={{ padding: "8px 12px", background: "#fdf4ff", borderRadius: 8, border: "1px solid #f0abfc", display: "inline-block" }}>
                    <p style={{ margin: 0, fontSize: "0.85rem", color: "#a21caf", fontWeight: 600, marginBottom: 4 }}>📋 Acta Formal de Consumos (Vouchers Quemados)</p>
                    <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                      <a 
                        href={`/control-consumos/${empresa.codigo_acceso}`} 
                        target="_blank" 
                        rel="noreferrer" 
                        style={{ color: "#c026d3", fontSize: "0.9rem", textDecoration: "none", fontWeight: 600 }}
                      >
                        {originUrl}/control-consumos/{empresa.codigo_acceso}
                      </a>
                      <button 
                        type="button"
                        onClick={() => navigator.clipboard.writeText(`${originUrl}/control-consumos/${empresa.codigo_acceso}`).then(() => alert("¡Link de acta de consumos copiado!"))}
                        style={{ background: "#c026d3", color: "white", border: "none", padding: "4px 8px", borderRadius: 4, cursor: "pointer", fontSize: "0.8rem", fontWeight: "bold" }}
                      >
                        Copiar
                      </button>
                      <button 
                        type="button"
                        onClick={() => {
                          const tel = (empresa.numero_contacto || "").replace(/\D/g, "");
                          const texto = `Hola ${empresa.nombre}, les compartimos el Acta Formal de Control de Vouchers y Consumos utilizados en destino para su auditoría y conformidad: ${originUrl}/control-consumos/${empresa.codigo_acceso}`;
                          window.open(`https://wa.me/${tel ? tel : ""}?text=${encodeURIComponent(texto)}`, "_blank");
                        }}
                        style={{ background: "#16a34a", color: "white", border: "none", padding: "4px 8px", borderRadius: 4, cursor: "pointer", fontSize: "0.8rem", fontWeight: "bold" }}
                      >
                        📲 WhatsApp
                      </button>
                    </div>
                  </div>

                  <div style={{ padding: "8px 12px", background: "#faf5ff", borderRadius: 8, border: "1px solid #e9d5ff", display: "inline-block" }}>
                    <p style={{ margin: 0, fontSize: "0.85rem", color: "#7e22ce", fontWeight: 600, marginBottom: 4 }}>
                      🔒 Links Personalizados (Terceros / Proveedores)
                    </p>
                    <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                      <span style={{ fontSize: "0.85rem", color: "#6b21a8", fontWeight: 500 }}>
                        {cantLinksPersonalizados > 0 ? `${cantLinksPersonalizados} link(s) creado(s)` : "Solo discos, parques, etc."}
                      </span>
                      <button 
                        type="button"
                        onClick={() => setModalLinksOpen(true)}
                        style={{ background: "#9333ea", color: "white", border: "none", padding: "4px 10px", borderRadius: 4, cursor: "pointer", fontSize: "0.8rem", fontWeight: "bold", display: "flex", alignItems: "center", gap: 4 }}
                      >
                        ⚙️ Crear / Administrar
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <form onSubmit={guardarEmpresa} style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
              <input
                value={empresaNombre}
                onChange={(e) => setEmpresaNombre(e.target.value)}
                style={{ width: "100%", maxWidth: 300 }}
                placeholder="Nombre de empresa"
              />
              <input
                value={empresaNumeroContacto}
                onChange={(e) => setEmpresaNumeroContacto(e.target.value)}
                style={{ width: "100%", maxWidth: 200 }}
                placeholder="Teléfono (opcional)"
              />
              <button>Guardar</button>
              <button type="button" onClick={cancelarEdicionEmpresa} style={{ background: "#e2e8f0" }}>
                Cancelar
              </button>
            </form>
          )}
          {empresaError && <p style={{ color: "red", marginTop: 6 }}>{empresaError}</p>}
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          {!editandoEmpresa && (
            <button onClick={() => setEditandoEmpresa(true)} style={{ padding: "6px 12px" }}>
              Editar empresa
            </button>
          )}
          <button
            onClick={eliminarEmpresa}
            style={{ padding: "6px 12px", background: "#fef2f2", color: "#ef4444", border: "1px solid #fee2e2", borderRadius: 4 }}
          >
            Eliminar empresa
          </button>
        </div>
      </div>


      {/* ================= NUEVO GRUPO ================= */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 20 }}>
        <h3>Nuevo Grupo</h3>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <button type="button" onClick={descargarPlantilla} style={{ background: "#4ade80", color: "#064e3b" }}>
            ⬇️ Descargar Plantilla
          </button>
          <label style={{
            background: "#3b82f6", color: "white", padding: "8px 12px", 
            borderRadius: 4, cursor: "pointer", fontWeight: "bold"
          }}>
            ⬆️ Subir Excel
            <input 
              type="file" 
              accept=".xlsx" 
              style={{ display: "none" }} 
              ref={fileInputRef}
              onChange={handleUploadExcel} 
            />
          </label>
        </div>
      </div>

      <form
        onSubmit={crearGrupo}
        style={{
          display: "grid",
          gap: 14,
          padding: 18,
          border: "1px solid #ddd",
          borderRadius: 8,
          marginBottom: 30,
          background: "#fafafa",
        }}
      >
        {/* ================= NOMBRE ================= */}
        <div>
          <label>Nombre del grupo</label>
          <input
            style={{ width: "100%" }}
            value={form.nombre}
            onChange={(e) => set("nombre", e.target.value)}
          />
        </div>

        {/* ================= PAX breakdown ================= */}
        <div style={{ display: "flex", gap: 10 }}>
          <div>
            <label>Estudiantes</label>
            <input
              type="number"
              style={{ width: 80 }}
              value={form.cantidad_estudiantes}
              onChange={(e) => set("cantidad_estudiantes", e.target.value)}
            />
          </div>
          <div>
            <label>Padres</label>
            <input
              type="number"
              style={{ width: 80 }}
              value={form.cantidad_padres}
              onChange={(e) => set("cantidad_padres", e.target.value)}
            />
          </div>
          <div>
            <label>Guias</label>
            <input
              type="number"
              style={{ width: 80 }}
              value={form.cantidad_guias}
              onChange={(e) => set("cantidad_guias", e.target.value)}
            />
          </div>
        </div>

        {/* ================= DISCOS ================= */}
        <div style={{ display: "flex", gap: 20 }}>
          <div>

            <div>
              <label>Discos incluidas</label>
              <input
                type="number"
                value={form.discos_compradas}
                onChange={(e) => set("discos_compradas", e.target.value)}
              />
            </div>
            <div>
              <label>🌟 Discos opcionales vendidas</label>
              <input
                type="number"
                min="0"
                value={form.discos_opcionales}
                onChange={(e) => set("discos_opcionales", e.target.value)}
                title="Cantidad de noches de disco opcionales que la empresa vendió (precio diferente al incluido)"
              />
            </div>
            {Number(form.discos_opcionales) > 0 && (
              <div style={{ marginTop: 8, padding: 8, background: "#fef9c3", borderRadius: 6, border: "1px solid #fde68a" }}>
                <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "#854d0e", marginBottom: 6 }}>
                  Desglose disco opcional (para liberación):
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <div>
                    <label style={{ fontSize: "0.74rem" }}>PAX</label>
                    <input
                      type="number"
                      min="0"
                      placeholder="Opc."
                      style={{ width: 65 }}
                      value={form.disco_opcional_estudiantes}
                      onChange={(e) => set("disco_opcional_estudiantes", e.target.value)}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: "0.74rem" }}>Acompañantes</label>
                    <input
                      type="number"
                      min="0"
                      placeholder="Opc."
                      style={{ width: 65 }}
                      value={form.disco_opcional_padres}
                      onChange={(e) => set("disco_opcional_padres", e.target.value)}
                    />
                  </div>
                  <div>
                    <label style={{ fontSize: "0.74rem" }}>Guías / Staff</label>
                    <input
                      type="number"
                      min="0"
                      placeholder="Opc."
                      style={{ width: 65 }}
                      value={form.disco_opcional_guias}
                      onChange={(e) => set("disco_opcional_guias", e.target.value)}
                    />
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* ================= FECHAS ================= */}
        <DateRangeField
          label="Fechas del viaje"
          start={form.fecha_entrada}
          end={form.fecha_salida}
          onStartChange={(value) => set("fecha_entrada", value)}
          onEndChange={(value) => set("fecha_salida", value)}
        />

        {/* ================= ALCOHOL ================= */}
        <div style={{ marginBottom: 15 }}>
          <label style={{ display: "block", marginBottom: 5, fontWeight: "bold" }}>Permiso de Alcohol / Modalidad:</label>
          <select
            value={form.es_mix_grupo ? "mix" : (form.permite_alcohol ? "con" : "sin")}
            onChange={(e) => {
              const val = e.target.value;
              if (val === "mix") {
                set("es_mix_grupo", true);
                set("permite_alcohol", false);
              } else if (val === "con") {
                set("es_mix_grupo", false);
                set("permite_alcohol", true);
              } else {
                set("es_mix_grupo", false);
                set("permite_alcohol", false);
              }
            }}
            style={{ width: "100%", padding: "8px", borderRadius: "4px", border: "1px solid #ccc" }}
          >
            <option value="sin">🟡 Sin Alcohol (Amarillo)</option>
            <option value="mix">🟠 Mix / Pulsera (Naranja)</option>
            <option value="con">🔴 Con Alcohol (Rojo)</option>
          </select>
        </div>

        {/* ================= CAMPAMENTO AMERICANO ================= */}
        <fieldset style={{ padding: 10 }}>
          <legend>Campamento Americano</legend>

          <label>
            <input
              type="checkbox"
              checked={form.campamento_acceso}
              onChange={(e) => set("campamento_acceso", e.target.checked)}
            />
            Acceso
          </label>

          <label style={{ marginLeft: 20 }}>
            <input
              type="checkbox"
              checked={form.campamento_con_comida}
              onChange={(e) => set("campamento_con_comida", e.target.checked)}
            />
            Con comida
          </label>
        </fieldset>

        {/* ================= ZACARIAS ================= */}
        <fieldset style={{ padding: 10 }}>
          <legend>Zacarias</legend>

          <label>
            <input
              type="checkbox"
              checked={form.zacarias_acceso}
              onChange={(e) => set("zacarias_acceso", e.target.checked)}
            />
            Acceso
          </label>

          <label style={{ marginLeft: 20 }}>
            <input
              type="checkbox"
              checked={form.zacarias_con_comida}
              onChange={(e) => set("zacarias_con_comida", e.target.checked)}
            />
            Con comida
          </label>

          <label style={{ marginLeft: 20, color: "#15803d", fontWeight: 600 }}>
            <input
              type="checkbox"
              checked={form.zacarias_ultimo_dia || false}
              onChange={(e) => set("zacarias_ultimo_dia", e.target.checked)}
            />
            🌲 Zacarías último día (Día de salida)
          </label>
        </fieldset>

        {/* ================= POOL ================= */}
        <fieldset style={{ padding: 10 }}>
          <legend>Pool Party</legend>

          <label>
            <input
              type="checkbox"
              checked={form.pool_acceso}
              onChange={(e) => set("pool_acceso", e.target.checked)}
            />
            Acceso
          </label>

          <label style={{ marginLeft: 20 }}>
            <input
              type="checkbox"
              checked={form.pool_con_comida}
              onChange={(e) => set("pool_con_comida", e.target.checked)}
            />
            Con comida
          </label>
        </fieldset>

        {/* ================= CENA DE VELAS ================= */}
        <fieldset style={{ padding: 10 }}>
          <legend>Cena de velas</legend>
          <label>
            <input
              type="checkbox"
              checked={form.cena_velas}
              onChange={(e) => set("cena_velas", e.target.checked)}
            />
            Contratar cena
          </label>
        </fieldset>

        {/* ================= BAR DE HIELO ================= */}
        <fieldset style={{ padding: 10 }}>
          <legend>Bar de hielo</legend>
          <label>
            <input
              type="checkbox"
              checked={form.bar_hielo}
              onChange={(e) => set("bar_hielo", e.target.checked)}
            />
            Contratar bar de hielo
          </label>
        </fieldset>

        {/* ================= NUEVOS EVENTOS ================= */}
        <fieldset style={{ padding: 10 }}>
          <legend>🏄 Actividades Adicionales</legend>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
            <label><input type="checkbox" checked={form.surf_acceso} onChange={(e) => set("surf_acceso", e.target.checked)} /> Surf</label>
            <label><input type="checkbox" checked={form.unipraias_acceso} onChange={(e) => set("unipraias_acceso", e.target.checked)} /> Parque Unipraias</label>
            <label><input type="checkbox" checked={form.beto_acceso} onChange={(e) => set("beto_acceso", e.target.checked)} /> Beto Carrero</label>
            <label><input type="checkbox" checked={form.barco_acceso} onChange={(e) => set("barco_acceso", e.target.checked)} /> Barco Pirata</label>
            <label><input type="checkbox" checked={form.cristo_acceso} onChange={(e) => set("cristo_acceso", e.target.checked)} /> Cristo Luz</label>
            <label><input type="checkbox" checked={form.quinta_comida_acceso} onChange={(e) => set("quinta_comida_acceso", e.target.checked)} /> Quinta Comida</label>
            <label><input type="checkbox" checked={form.multiparque_acceso} onChange={(e) => set("multiparque_acceso", e.target.checked)} /> Multiparque</label>
            <label><input type="checkbox" checked={form.parador_acceso} onChange={(e) => set("parador_acceso", e.target.checked)} /> Parador</label>
          </div>
          {form.quinta_comida_acceso && (
            <div style={{ marginTop: 10, padding: 10, background: "#fff1f2", border: "1px solid #fecdd3", borderRadius: 6, display: "grid", gap: 8 }}>
              <strong style={{ fontSize: "0.85rem", color: "#9f1239" }}>🍽️ Datos para proveedores de Quinta Comida</strong>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr", gap: 8 }}>
                <label style={{ fontSize: "0.8rem", display: "flex", flexDirection: "column", gap: 2 }}>
                  🌾 Celíacos
                  <input
                    type="number"
                    min={0}
                    value={form.cantidad_celiacos}
                    onChange={(e) => set("cantidad_celiacos", e.target.value)}
                    style={{ padding: 5 }}
                  />
                </label>
                <label style={{ fontSize: "0.8rem", display: "flex", flexDirection: "column", gap: 2 }}>
                  Otras restricciones / dietas
                  <input
                    type="text"
                    placeholder="Ej: 2 vegetarianos, 1 sin lactosa"
                    value={form.restricciones_alimentarias}
                    onChange={(e) => set("restricciones_alimentarias", e.target.value)}
                    style={{ padding: 5 }}
                  />
                </label>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <label style={{ fontSize: "0.8rem", display: "flex", flexDirection: "column", gap: 2 }}>
                  📞 Contacto del grupo (opcional)
                  <input
                    type="text"
                    placeholder="Si es distinto al de la empresa"
                    value={form.contacto_grupo}
                    onChange={(e) => set("contacto_grupo", e.target.value)}
                    style={{ padding: 5 }}
                  />
                </label>
                <label style={{ fontSize: "0.8rem", display: "flex", flexDirection: "column", gap: 2 }}>
                  📝 Nota para proveedores (opcional)
                  <input
                    type="text"
                    placeholder="Ej: Entregar separado los celíacos"
                    value={form.notas_quinta_comida}
                    onChange={(e) => set("notas_quinta_comida", e.target.value)}
                    style={{ padding: 5 }}
                  />
                </label>
              </div>
            </div>
          )}
        </fieldset>

        <button>Crear grupo</button>
      </form>

      {/* ================= LISTA GRUPOS ================= */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 15 }}>
        <h3 style={{ margin: 0 }}>Grupos</h3>
        {grupos.length > 0 && (
          <button 
            onClick={descargarExcelGrupos}
            style={{ 
              background: "#10b981", 
              color: "white", 
              border: "none", 
              padding: "8px 16px", 
              borderRadius: 6, 
              cursor: "pointer",
              fontWeight: "bold",
              display: "flex",
              alignItems: "center",
              gap: 8
            }}
          >
            📊 Descargar Excel
          </button>
        )}
      </div>

      {grupos.map((g) => (
        <div
          key={g.id}
          style={{
            border: "1px solid #ddd",
            padding: 10,
            marginBottom: 8,
            borderRadius: 6,
            background: "#fff",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center"
          }}
        >
          <div>
            <b>{g.nombre}</b> — {g.cantidad_estudiantes} est | {g.cantidad_padres} pdr | {g.cantidad_guias} guia ({g.cantidad_pax} total)<br />
            <small>{g.fecha_entrada} → {g.fecha_salida}</small>
            {(g.discos_opcionales > 0) && (
              <span style={{ marginLeft: 8, background: "#fef9c3", color: "#854d0e", padding: "1px 6px", borderRadius: 4, fontSize: "0.75rem", fontWeight: 700 }}>
                🌟 {g.discos_opcionales} disco(s) opcional(es)
                {(g.disco_opcional_estudiantes != null || g.disco_opcional_padres != null || g.disco_opcional_guias != null) && (
                  <> ({g.disco_opcional_estudiantes ?? 0} PAX · {g.disco_opcional_padres ?? 0} Acomp · {g.disco_opcional_guias ?? 0} Guías)</>
                )}
              </span>
            )}
            {g.quinta_comida_acceso && (
              <span style={{ marginLeft: 6, background: "#ecfdf5", color: "#047857", border: "1px solid #6ee7b7", padding: "1px 6px", borderRadius: 4, fontSize: "0.75rem", fontWeight: 700 }}>
                🍔 5ta Comida
              </span>
            )}
            {(g.cantidad_celiacos > 0) && (
              <span style={{ marginLeft: 6, background: "#fff1f2", color: "#be123c", border: "1px solid #fecdd3", padding: "1px 6px", borderRadius: 4, fontSize: "0.75rem", fontWeight: 700 }}>
                🌾 {g.cantidad_celiacos} {g.cantidad_celiacos === 1 ? "celíaco" : "celíacos"}
              </span>
            )}
            {g.zacarias_ultimo_dia && (
              <span style={{ marginLeft: 6, background: "#f0fdf4", color: "#15803d", border: "1px solid #86efac", padding: "1px 6px", borderRadius: 4, fontSize: "0.75rem", fontWeight: 700 }}>
                🌲 Zacarías último día
              </span>
            )}
          </div>

          <div style={{ display: "flex", gap: 10 }}>
            <button onClick={() => handleEditClick(g)} style={{ padding: "5px 10px", fontSize: "0.8rem", cursor: "pointer" }}>
              Editar
            </button>
            <button
              onClick={() => eliminarGrupo(g.id)}
              style={{ padding: "5px 10px", fontSize: "0.8rem", background: "#fef2f2", color: "#ef4444", border: "1px solid #fee2e2", borderRadius: 4, cursor: "pointer" }}
            >
              Eliminar
            </button>
          </div>
        </div>
      ))}

      {/* ================= MODAL EDITAR ================= */}
      {editingGroup && (
        <div style={{
          position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)",
          display: "flex", alignItems: "center", justifyContent: "center", zIndex: 999
        }}>
          <div style={{
            background: "white", padding: 20, borderRadius: 8, width: 500, maxHeight: "90vh", overflowY: "auto"
          }}>
            <h3>Editar Grupo</h3>
            <form onSubmit={guardarEdicion} style={{ display: "grid", gap: 10 }}>

              {/* COPY PASTE OF FORM INPUTS LINKED TO editForm / setEdit */}
              <div>
                <label>Nombre</label>
                <input style={{ width: "100%" }} value={editForm.nombre} onChange={e => setEdit("nombre", e.target.value)} />
              </div>

              <div style={{ display: "flex", gap: 10 }}>
                <label>Est: <input type="number" style={{ width: 50 }} value={editForm.cantidad_estudiantes} onChange={e => setEdit("cantidad_estudiantes", e.target.value)} /></label>
                <label>Pdr: <input type="number" style={{ width: 50 }} value={editForm.cantidad_padres} onChange={e => setEdit("cantidad_padres", e.target.value)} /></label>
                <label>Gui: <input type="number" style={{ width: 50 }} value={editForm.cantidad_guias} onChange={e => setEdit("cantidad_guias", e.target.value)} /></label>
              </div>

              <div>
                <label>Discos incluidas: <input type="number" value={editForm.discos_compradas} onChange={e => setEdit("discos_compradas", e.target.value)} /></label>
              </div>
              <div>
                <label>🌟 Discos opcionales: <input type="number" min="0" title="Discos opcionales vendidas por la empresa" value={editForm.discos_opcionales} onChange={e => setEdit("discos_opcionales", e.target.value)} /></label>
              </div>
              {Number(editForm.discos_opcionales) > 0 && (
                <div style={{ padding: 8, background: "#fef9c3", borderRadius: 6, border: "1px solid #fde68a" }}>
                  <div style={{ fontSize: "0.78rem", fontWeight: 700, color: "#854d0e", marginBottom: 4 }}>
                    Desglose disco opcional (para liberación):
                  </div>
                  <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                    <label style={{ fontSize: "0.8rem" }}>PAX: <input type="number" min="0" placeholder="Opc." style={{ width: 55 }} value={editForm.disco_opcional_estudiantes} onChange={e => setEdit("disco_opcional_estudiantes", e.target.value)} /></label>
                    <label style={{ fontSize: "0.8rem" }}>Acompañantes: <input type="number" min="0" placeholder="Opc." style={{ width: 55 }} value={editForm.disco_opcional_padres} onChange={e => setEdit("disco_opcional_padres", e.target.value)} /></label>
                    <label style={{ fontSize: "0.8rem" }}>Guías/Staff: <input type="number" min="0" placeholder="Opc." style={{ width: 55 }} value={editForm.disco_opcional_guias} onChange={e => setEdit("disco_opcional_guias", e.target.value)} /></label>
                  </div>
                </div>
              )}

              <DateRangeField
                label="Fechas"
                start={editForm.fecha_entrada}
                end={editForm.fecha_salida}
                onStartChange={(value) => setEdit("fecha_entrada", value)}
                onEndChange={(value) => setEdit("fecha_salida", value)}
                compact
              />

              <div style={{ margin: "5px 0" }}>
                <label style={{ display: "block", marginBottom: 3, fontWeight: "bold" }}>Alcohol:</label>
                <select
                  value={editForm.es_mix_grupo ? "mix" : (editForm.permite_alcohol ? "con" : "sin")}
                  onChange={(e) => {
                    const val = e.target.value;
                    if (val === "mix") {
                      setEdit("es_mix_grupo", true);
                      setEdit("permite_alcohol", false);
                    } else if (val === "con") {
                      setEdit("es_mix_grupo", false);
                      setEdit("permite_alcohol", true);
                    } else {
                      setEdit("es_mix_grupo", false);
                      setEdit("permite_alcohol", false);
                    }
                  }}
                  style={{ width: "100%", padding: "4px", borderRadius: "4px", border: "1px solid #ccc" }}
                >
                  <option value="sin">🟡 Sin Alcohol</option>
                  <option value="mix">🟠 Mix / Pulsera</option>
                  <option value="con">🔴 Con Alcohol</option>
                </select>
              </div>

              <div style={{ border: "1px solid #eee", padding: 5 }}>
                <b>Campamento Americano:</b>
                <label><input type="checkbox" checked={editForm.campamento_acceso || false} onChange={e => setEdit("campamento_acceso", e.target.checked)} /> Acceso</label>
                <label style={{ marginLeft: 10 }}><input type="checkbox" checked={editForm.campamento_con_comida || false} onChange={e => setEdit("campamento_con_comida", e.target.checked)} /> Comida</label>
              </div>

              <div style={{ border: "1px solid #eee", padding: 5 }}>
                <b>Zacarias:</b>
                <label><input type="checkbox" checked={editForm.zacarias_acceso || false} onChange={e => setEdit("zacarias_acceso", e.target.checked)} /> Acceso</label>
                <label style={{ marginLeft: 10 }}><input type="checkbox" checked={editForm.zacarias_con_comida || false} onChange={e => setEdit("zacarias_con_comida", e.target.checked)} /> Comida</label>
                <label style={{ marginLeft: 10, color: "#15803d", fontWeight: 600 }}><input type="checkbox" checked={editForm.zacarias_ultimo_dia || false} onChange={e => setEdit("zacarias_ultimo_dia", e.target.checked)} /> 🌲 Último día (Salida)</label>
              </div>

              <div style={{ border: "1px solid #eee", padding: 5 }}>
                <b>Pool:</b>
                <label><input type="checkbox" checked={editForm.pool_acceso} onChange={e => setEdit("pool_acceso", e.target.checked)} /> Acceso</label>
                <label style={{ marginLeft: 10 }}><input type="checkbox" checked={editForm.pool_con_comida} onChange={e => setEdit("pool_con_comida", e.target.checked)} /> Comida</label>
              </div>

              <div style={{ border: "1px solid #eee", padding: 5 }}>
                <b>Cena de velas:</b>
                <label><input type="checkbox" checked={editForm.cena_velas} onChange={e => setEdit("cena_velas", e.target.checked)} /> Contratar cena</label>
              </div>

              <div style={{ border: "1px solid #eee", padding: 5 }}>
                <b>Bar de hielo:</b>
                <label><input type="checkbox" checked={editForm.bar_hielo} onChange={e => setEdit("bar_hielo", e.target.checked)} /> Contratar bar de hielo</label>
              </div>

              <div style={{ border: "1px solid #eee", padding: 5 }}>
                <b>🏄 Actividades Adicionales:</b>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4, marginTop: 4 }}>
                  <label><input type="checkbox" checked={editForm.surf_acceso} onChange={e => setEdit("surf_acceso", e.target.checked)} /> Surf</label>
                  <label><input type="checkbox" checked={editForm.unipraias_acceso} onChange={e => setEdit("unipraias_acceso", e.target.checked)} /> Parque Unipraias</label>
                  <label><input type="checkbox" checked={editForm.beto_acceso} onChange={e => setEdit("beto_acceso", e.target.checked)} /> Beto Carrero</label>
                  <label><input type="checkbox" checked={editForm.barco_acceso} onChange={e => setEdit("barco_acceso", e.target.checked)} /> Barco Pirata</label>
                  <label><input type="checkbox" checked={editForm.cristo_acceso} onChange={e => setEdit("cristo_acceso", e.target.checked)} /> Cristo Luz</label>
                  <label><input type="checkbox" checked={editForm.quinta_comida_acceso || false} onChange={e => setEdit("quinta_comida_acceso", e.target.checked)} /> Quinta Comida</label>
                  <label><input type="checkbox" checked={editForm.multiparque_acceso || false} onChange={e => setEdit("multiparque_acceso", e.target.checked)} /> Multiparque</label>
                  <label><input type="checkbox" checked={editForm.parador_acceso || false} onChange={e => setEdit("parador_acceso", e.target.checked)} /> Parador</label>
                </div>
                {editForm.quinta_comida_acceso && (
                  <div style={{ marginTop: 8, padding: 8, background: "#fff1f2", border: "1px solid #fecdd3", borderRadius: 6, display: "grid", gap: 6 }}>
                    <strong style={{ fontSize: "0.8rem", color: "#9f1239" }}>🍽️ Datos Quinta Comida (proveedores)</strong>
                    <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr", gap: 6 }}>
                      <label style={{ fontSize: "0.78rem", display: "flex", flexDirection: "column", gap: 2 }}>
                        🌾 Celíacos
                        <input
                          type="number"
                          min={0}
                          value={editForm.cantidad_celiacos}
                          onChange={e => setEdit("cantidad_celiacos", e.target.value)}
                          style={{ padding: 4 }}
                        />
                      </label>
                      <label style={{ fontSize: "0.78rem", display: "flex", flexDirection: "column", gap: 2 }}>
                        Otras restricciones
                        <input
                          type="text"
                          placeholder="Ej: 2 vegetarianos, 1 sin lactosa"
                          value={editForm.restricciones_alimentarias}
                          onChange={e => setEdit("restricciones_alimentarias", e.target.value)}
                          style={{ padding: 4 }}
                        />
                      </label>
                    </div>
                    <label style={{ fontSize: "0.78rem", display: "flex", flexDirection: "column", gap: 2 }}>
                      📞 Contacto del grupo (opcional)
                      <input
                        type="text"
                        placeholder="Si es distinto al de la empresa"
                        value={editForm.contacto_grupo}
                        onChange={e => setEdit("contacto_grupo", e.target.value)}
                        style={{ padding: 4 }}
                      />
                    </label>
                    <label style={{ fontSize: "0.78rem", display: "flex", flexDirection: "column", gap: 2 }}>
                      📝 Nota para proveedores (opcional)
                      <input
                        type="text"
                        placeholder="Ej: Entregar separado los celíacos"
                        value={editForm.notas_quinta_comida}
                        onChange={e => setEdit("notas_quinta_comida", e.target.value)}
                        style={{ padding: 4 }}
                      />
                    </label>
                  </div>
                )}
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 10 }}>
                <button type="button" onClick={() => setEditingGroup(null)} style={{ background: "gray", color: "white" }}>Cancelar</button>
                <button style={{ background: "blue", color: "white" }}>Guardar</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Edición de Grupo */}
      {/* ... (código existente del modal se mantiene intacto) */}

      <div className="card mt-4">
        <h2>Horarios Personalizados en Servicios</h2>
        <p style={{ color: "#666", fontSize: "0.9rem" }}>
          Estos son los horarios que la empresa ve en su portal para cada día. Se configuran desde el Calendario.
        </p>
        {horariosPersonalizados.length === 0 ? (
          <p>No hay horarios personalizados asignados a esta empresa.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Servicio</th>
                <th>Fecha</th>
                <th>Horario en Portal</th>
                <th>Nota</th>
              </tr>
            </thead>
            <tbody>
              {horariosPersonalizados.map(h => (
                <tr key={h.id}>
                  <td><b>{h.servicio_nombre}</b> ({h.servicio_tipo})</td>
                  <td>{h.fecha}</td>
                  <td><span style={{ background: "#e0f2fe", color: "#0369a1", padding: "2px 6px", borderRadius: 4, fontWeight: "bold" }}>{h.horario}</span></td>
                  <td>{h.nota || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <ModalLinksPersonalizados
        empresa={empresa}
        isOpen={modalLinksOpen}
        onClose={() => {
          setModalLinksOpen(false);
          cargar();
        }}
      />

    </div>
  );
}

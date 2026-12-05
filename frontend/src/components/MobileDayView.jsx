import { useMemo, useState, useCallback, useEffect } from "react";
import api from "../api";
import { isEventoMatch } from "../utils/eventUtils";

const DAY_NAMES = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"];
const SHORT_MONTHS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];

const today = () => {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
};

function formatHuman(date) {
  return `${DAY_NAMES[date.getDay()]} ${date.getDate()} ${SHORT_MONTHS[date.getMonth()]} ${date.getFullYear()}`;
}

function iso(date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

const getCleanId = (idStr) => {
  if (typeof idStr === "string" && idStr.startsWith("id-")) {
    return Number(idStr.replace("id-", ""));
  }
  return Number(idStr);
};

export default function MobileDayView({
  resources = [],
  events = [],
  loading = false,
  initialDate = null,
  filtroServicio = "todos",
  readOnly = false,
  onRecargar = null,
}) {
  const [currentDate, setCurrentDate] = useState(() => initialDate || today());
  const [eventosBase, setEventosBase] = useState([]);
  const [tematicas, setTematicas] = useState([]);
  const [feedback, setFeedback] = useState(null);

  // Modales
  const [modalAsignarOpen, setModalAsignarOpen] = useState(false);
  const [modalServicioOpen, setModalServicioOpen] = useState(false);
  const [servicioEditando, setServicioEditando] = useState(null);

  // Formulario Asignación
  const [empresaSeleccionada, setEmpresaSeleccionada] = useState("");
  const [grupoSeleccionado, setGrupoSeleccionado] = useState("todos");
  const [servicioSeleccionado, setServicioSeleccionado] = useState("");
  const [horarioAsignar, setHorarioAsignar] = useState("");
  const [esOpcionalAsignar, setEsOpcionalAsignar] = useState(false);
  const [paxOpcionalAsignar, setPaxOpcionalAsignar] = useState("");
  const [paxOpcEstudiantes, setPaxOpcEstudiantes] = useState("");
  const [paxOpcPadres, setPaxOpcPadres] = useState("");
  const [paxOpcGuias, setPaxOpcGuias] = useState("");
  const [editandoAsignacionId, setEditandoAsignacionId] = useState(null);
  const [editandoEventoIdNum, setEditandoEventoIdNum] = useState(null);
  const [guardando, setGuardando] = useState(false);

  // Formulario Crear / Editar Servicio del día
  const [eventoBaseId, setEventoBaseId] = useState("");
  const [tipoAlcohol, setTipoAlcohol] = useState("sin");
  const [tematicaId, setTematicaId] = useState("");
  const [horarioServicio, setHorarioServicio] = useState("");
  const [showServicio, setShowServicio] = useState("");
  const [animadorServicio, setAnimadorServicio] = useState("");
  const [guardandoServicio, setGuardandoServicio] = useState(false);

  useEffect(() => {
    if (initialDate && !isNaN(initialDate.getTime())) {
      setCurrentDate(initialDate);
    }
  }, [initialDate]);

  const currentISO = iso(currentDate);
  const currentMonthKey = `${currentDate.getFullYear()}-${currentDate.getMonth()}`;

  // Cargar catálogo de eventos base y temáticas para administradores
  useEffect(() => {
    if (readOnly) return;
    let isMounted = true;
    const fetchCatalogos = async () => {
      try {
        const [resEv, resTem] = await Promise.all([
          api.get("/eventos/"),
          api.get("/tematicas/").catch(() => ({ data: [] })),
        ]);
        if (isMounted) {
          setEventosBase(resEv.data || []);
          setTematicas(resTem.data || []);
        }
      } catch (err) {
        console.error("Error al cargar eventos base en mobile:", err);
      }
    };
    fetchCatalogos();
    return () => {
      isMounted = false;
    };
  }, [readOnly]);

  // Limpiar feedback tras 4 segundos
  useEffect(() => {
    if (!feedback) return;
    const timer = setTimeout(() => setFeedback(null), 4000);
    return () => clearTimeout(timer);
  }, [feedback]);

  const resourceInfo = useMemo(() => {
    const map = new Map();
    resources.forEach((res) => {
      map.set(String(res.id), {
        id: res.id,
        group: res.extendedProps?.grupoNombre || res.title,
        company: res.extendedProps?.empresaNombre,
        companyId: res.extendedProps?.empresaId,
        pax: res.extendedProps?.pax,
        fechaEntrada: res.extendedProps?.fechaEntrada,
        fechaSalida: res.extendedProps?.fechaSalida,
      });
    });
    return map;
  }, [resources]);

  const matchesCurrentDate = useCallback(
    (value) => {
      if (!value) return false;
      if (value instanceof Date) {
        return iso(value) === currentISO;
      }
      return String(value).slice(0, 10) === currentISO;
    },
    [currentISO]
  );

  const globalEvents = useMemo(() => {
    return events
      .filter((evt) => {
        const resourceId = String(evt.resourceId);
        return (
          (resourceId === "eventos" || resourceId.startsWith("servicio-"))
          && matchesCurrentDate(evt.start)
        );
      })
      .filter((evt) => evt.extendedProps?.tipo !== "resumen_servicios")
      .map((evt) => {
        const props = evt.extendedProps || {};
        const esPrivadoFlag = props.es_privado ?? evt.es_privado ?? evt?.extendedProps?.es_privado;
        const esPrivadoExtra = props.empresa_privada_id || props.empresa_privada_nombre || props.empresa_privada;
        const esPrivado = Boolean(esPrivadoFlag || esPrivadoExtra);
        const textColor = evt.textColor || props.textColor;
        const cleanFid = getCleanId(evt.id);
        return {
          id: evt.id || evt.start,
          fechaEventoId: cleanFid,
          eventoId: props.evento_id,
          title: evt.title || props.evento_nombre || "Servicio",
          horario: props.horario,
          tematica: props.tematica_nombre,
          tematicaId: props.tematica_id,
          ocupacion: props.ocupacion,
          capacidad: props.capacidad,
          tipo: props.evento_tipo,
          color: evt.backgroundColor || "#0f172a",
          textColor,
          conAlcohol: props.con_alcohol,
          esMixEvento: props.es_mix_evento,
          esPrivado,
          show: props.show,
          animador: props.animador,
          cantidadCajas: props.cantidad_cajas,
          cantidadSeguridad: props.cantidad_seguridad,
          cantidadLimpieza: props.cantidad_limpieza,
          cantidadAmbulancias: props.cantidad_ambulancias,
        };
      });
  }, [events, matchesCurrentDate]);

  const groupEntries = useMemo(() => {
    const seen = new Set();
    const entries = events
      .filter((evt) => evt.resourceId && !String(evt.resourceId).startsWith("servicio-"))
      .filter((evt) => matchesCurrentDate(evt.start))
      .filter((evt) => {
        const tipo = evt.extendedProps?.tipo;
        return (
          tipo === "asignacion"
          || tipo === "grupo"
          || tipo === "asignacion_readonly"
          || tipo === "grupo_readonly"
        );
      })
      .filter((evt) => {
        if (filtroServicio === "todos") return true;
        const tipo = evt.extendedProps?.tipo;
        if (tipo === "grupo" || tipo === "grupo_readonly") return false;
        return isEventoMatch(evt, filtroServicio);
      })
      .map((evt) => {
        const info = resourceInfo.get(String(evt.resourceId)) || {};
        const rawKey = evt.extendedProps?.asignacion_id ?? evt.id ?? `${evt.resourceId}-${evt.start}-${evt.extendedProps?.tipo}`;
        const uniqueKey = String(rawKey);
        const props = evt.extendedProps || {};
        let label = evt.title;
        if (props.horario && !label.includes(props.horario)) {
          label += ` (${props.horario})`;
        }
        return {
          id: uniqueKey,
          company: info.company || props.empresa_nombre || "Empresa",
          companyId: info.companyId || props.empresa_id,
          group: info.group || evt.title || "Grupo",
          grupoId: evt.resourceId,
          pax: info.pax != null ? info.pax : props.grupo_pax_total,
          label: label,
          tipo: props.tipo,
          color: evt.backgroundColor,
          asignacionId: props.asignacion_id,
          eventoIdNum: props.evento_id_num,
          nombreEvento: props.nombre_evento,
          horario: props.horario,
          esOpcional: props.es_opcional,
          paxOpcional: props.pax_opcional,
          paxOpcionalEstudiantes: props.pax_opcional_estudiantes,
          paxOpcionalPadres: props.pax_opcional_padres,
          paxOpcionalGuias: props.pax_opcional_guias,
          eventoTipo: props.evento_tipo,
          grupoEstudiantes: props.grupo_estudiantes,
          grupoPadres: props.grupo_padres,
          grupoGuias: props.grupo_guias,
        };
      })
      .filter((entry) => {
        if (seen.has(entry.id)) return false;
        seen.add(entry.id);
        return true;
      });

    return entries.sort((a, b) => {
      if (a.company === b.company) {
        return a.group.localeCompare(b.group);
      }
      return a.company.localeCompare(b.company);
    });
  }, [events, matchesCurrentDate, resourceInfo, filtroServicio]);

  // Lista de empresas y sus grupos presentes en la fecha actual
  const empresasDelDia = useMemo(() => {
    const map = new Map();
    groupEntries.forEach((entry) => {
      const compKey = String(entry.companyId || entry.company);
      if (!map.has(compKey)) {
        map.set(compKey, {
          id: entry.companyId,
          nombre: entry.company,
          grupos: new Map(),
        });
      }
      const comp = map.get(compKey);
      const gId = String(entry.grupoId);
      if (!comp.grupos.has(gId)) {
        comp.grupos.set(gId, {
          grupoId: entry.grupoId,
          grupoNombre: entry.group,
          pax: entry.pax,
        });
      }
    });

    return Array.from(map.values()).map((emp) => ({
      ...emp,
      grupos: Array.from(emp.grupos.values()),
    })).sort((a, b) => a.nombre.localeCompare(b.nombre));
  }, [groupEntries]);

  const monthOptions = useMemo(() => {
    const validDates = events
      .map((evt) => (evt?.start instanceof Date ? evt.start : new Date(evt?.start)))
      .filter((d) => d instanceof Date && !Number.isNaN(d.getTime()));

    if (validDates.length === 0) {
      const year = currentDate.getFullYear();
      const month = currentDate.getMonth();
      return [{
        key: `${year}-${month}`,
        year,
        month,
        label: `${SHORT_MONTHS[month]} ${year}`,
      }];
    }

    let min = new Date(validDates[0].getFullYear(), validDates[0].getMonth(), 1);
    let max = new Date(validDates[0].getFullYear(), validDates[0].getMonth(), 1);

    validDates.forEach((d) => {
      const normalized = new Date(d.getFullYear(), d.getMonth(), 1);
      if (normalized < min) min = normalized;
      if (normalized > max) max = normalized;
    });

    const options = [];
    const cursor = new Date(min.getFullYear(), min.getMonth(), 1);
    const end = new Date(max.getFullYear(), max.getMonth(), 1);

    while (cursor <= end) {
      const year = cursor.getFullYear();
      const month = cursor.getMonth();
      options.push({
        key: `${year}-${month}`,
        year,
        month,
        label: `${SHORT_MONTHS[month]} ${year}`,
      });
      cursor.setMonth(cursor.getMonth() + 1);
    }

    const hasCurrent = options.some((opt) => opt.key === currentMonthKey);
    if (!hasCurrent) {
      const year = currentDate.getFullYear();
      const month = currentDate.getMonth();
      options.push({
        key: `${year}-${month}`,
        year,
        month,
        label: `${SHORT_MONTHS[month]} ${year}`,
      });
      options.sort((a, b) => (a.year - b.year) || (a.month - b.month));
    }

    return options;
  }, [events, currentDate, currentMonthKey]);

  const changeDay = (delta) => {
    setCurrentDate((prev) => {
      const next = new Date(prev);
      next.setDate(next.getDate() + delta);
      return next;
    });
  };

  const goToday = () => setCurrentDate(today());

  const handleMonthChange = (e) => {
    const [yearStr, monthStr] = e.target.value.split("-");
    const year = Number(yearStr);
    const month = Number(monthStr);
    if (Number.isNaN(year) || Number.isNaN(month)) return;
    const day = currentDate.getDate();
    const maxDay = new Date(year, month + 1, 0).getDate();
    const nextDay = Math.min(day, maxDay);
    setCurrentDate(new Date(year, month, nextDay));
  };

  // -------------------------------------------------------------
  // ACCIONES DE ASIGNACIÓN
  // -------------------------------------------------------------
  const abrirModalAsignarGeneral = () => {
    const primerEmpresa = empresasDelDia[0];
    setEmpresaSeleccionada(primerEmpresa ? String(primerEmpresa.id || primerEmpresa.nombre) : "");
    setGrupoSeleccionado("todos");
    const primerServicio = globalEvents[0];
    setServicioSeleccionado(primerServicio ? String(primerServicio.fechaEventoId || primerServicio.eventoId) : "");
    setHorarioAsignar(primerServicio?.horario || "");
    setEsOpcionalAsignar(false);
    setPaxOpcionalAsignar("");
    setPaxOpcEstudiantes("");
    setPaxOpcPadres("");
    setPaxOpcGuias("");
    setEditandoAsignacionId(null);
    setEditandoEventoIdNum(null);
    setModalAsignarOpen(true);
  };

  const abrirModalAsignarGrupo = (entry) => {
    const empMatch = empresasDelDia.find(
      (e) => String(e.id || e.nombre) === String(entry.companyId || entry.company)
    );
    setEmpresaSeleccionada(empMatch ? String(empMatch.id || empMatch.nombre) : String(entry.companyId || entry.company));
    setGrupoSeleccionado(String(entry.grupoId));
    const primerServicio = globalEvents[0];
    setServicioSeleccionado(primerServicio ? String(primerServicio.fechaEventoId || primerServicio.eventoId) : "");
    setHorarioAsignar(primerServicio?.horario || "");
    setEsOpcionalAsignar(false);
    setPaxOpcionalAsignar("");
    setPaxOpcEstudiantes("");
    setPaxOpcPadres("");
    setPaxOpcGuias("");
    setEditandoAsignacionId(null);
    setEditandoEventoIdNum(null);
    setModalAsignarOpen(true);
  };

  const abrirModalModificarAsignacion = (entry) => {
    const empMatch = empresasDelDia.find(
      (e) => String(e.id || e.nombre) === String(entry.companyId || entry.company)
    );
    setEmpresaSeleccionada(empMatch ? String(empMatch.id || empMatch.nombre) : String(entry.companyId || entry.company));
    setGrupoSeleccionado(String(entry.grupoId));
    setServicioSeleccionado(entry.eventoIdNum ? String(entry.eventoIdNum) : "");
    setHorarioAsignar(entry.horario || "");
    setEsOpcionalAsignar(Boolean(entry.esOpcional));
    setPaxOpcionalAsignar(entry.paxOpcional != null ? String(entry.paxOpcional) : "");
    if (entry.paxOpcionalEstudiantes != null || entry.paxOpcionalPadres != null || entry.paxOpcionalGuias != null) {
      setPaxOpcEstudiantes(String(entry.paxOpcionalEstudiantes ?? 0));
      setPaxOpcPadres(String(entry.paxOpcionalPadres ?? 0));
      setPaxOpcGuias(String(entry.paxOpcionalGuias ?? 0));
    } else if (entry.paxOpcional != null) {
      setPaxOpcEstudiantes(String(entry.paxOpcional));
      setPaxOpcPadres("0");
      setPaxOpcGuias("0");
    } else {
      setPaxOpcEstudiantes("");
      setPaxOpcPadres("");
      setPaxOpcGuias("");
    }
    setEditandoAsignacionId(entry.asignacionId || null);
    setEditandoEventoIdNum(entry.eventoIdNum || null);
    setModalAsignarOpen(true);
  };

  const handleServicioChange = (val) => {
    setServicioSeleccionado(val);
    // Si coincide con un evento global ya abierto hoy, sugerir su horario
    const evGlobal = globalEvents.find(
      (g) => String(g.fechaEventoId) === String(val) || String(g.eventoId) === String(val)
    );
    if (evGlobal && evGlobal.horario) {
      setHorarioAsignar(evGlobal.horario);
    }
  };

  const guardarAsignacion = async () => {
    if (!servicioSeleccionado) {
      alert("Por favor seleccioná un servicio");
      return;
    }

    const empObj = empresasDelDia.find(
      (e) => String(e.id || e.nombre) === String(empresaSeleccionada)
    );

    let gruposDestino = [];
    if (grupoSeleccionado === "todos") {
      if (!empObj || empObj.grupos.length === 0) {
        alert("No hay grupos para la empresa seleccionada en esta fecha");
        return;
      }
      gruposDestino = empObj.grupos;
    } else {
      const gObj = empObj?.grupos.find((g) => String(g.grupoId) === String(grupoSeleccionado));
      gruposDestino = [gObj || { grupoId: Number(grupoSeleccionado) }];
    }

    // Resolver evento_id y fecha_evento_id
    const evGlobal = globalEvents.find(
      (g) => String(g.fechaEventoId) === String(servicioSeleccionado) || String(g.eventoId) === String(servicioSeleccionado)
    );
    const evBase = eventosBase.find((e) => String(e.id) === String(servicioSeleccionado));

    const finalEventoId = evGlobal?.eventoId || evBase?.id || Number(servicioSeleccionado);
    const finalFechaEventoId = evGlobal?.fechaEventoId || null;
    const tipoSel = String(evGlobal?.tipo || evBase?.tipo || "").toUpperCase();
    const esDiscoSel = tipoSel === "DISCO";

    const tieneDesglose = esDiscoSel && esOpcionalAsignar && (paxOpcEstudiantes !== "" || paxOpcPadres !== "" || paxOpcGuias !== "");
    const estNum = tieneDesglose ? (parseInt(paxOpcEstudiantes || "0", 10) || 0) : null;
    const pdrNum = tieneDesglose ? (parseInt(paxOpcPadres || "0", 10) || 0) : null;
    const guiNum = tieneDesglose ? (parseInt(paxOpcGuias || "0", 10) || 0) : null;
    const paxOpcNum = tieneDesglose
      ? (estNum + pdrNum + guiNum)
      : (esOpcionalAsignar && paxOpcionalAsignar !== "" ? parseInt(paxOpcionalAsignar, 10) : null);

    setGuardando(true);
    let exitos = 0;
    const errores = [];

    if (editandoAsignacionId && gruposDestino.length === 1 && Number(finalEventoId) === Number(editandoEventoIdNum)) {
      try {
        await api.put(`/calendario/asignacion/${editandoAsignacionId}`, {
          es_opcional: Boolean(esOpcionalAsignar),
          pax_opcional: esOpcionalAsignar ? paxOpcNum : 0,
          pax_opcional_estudiantes: esOpcionalAsignar ? estNum : null,
          pax_opcional_padres: esOpcionalAsignar ? pdrNum : null,
          pax_opcional_guias: esOpcionalAsignar ? guiNum : null,
        });
        exitos = 1;
      } catch (err) {
        const detail = err.response?.data?.detail;
        const msg = typeof detail === "string" ? detail : (err.message || "Error al actualizar");
        errores.push(msg);
      }
    } else {
      for (const g of gruposDestino) {
        try {
          await api.post(`/calendario/grupo/${g.grupoId}/asignar`, {
            evento_id: finalEventoId,
            fecha: currentISO,
            fecha_evento_id: finalFechaEventoId,
            es_opcional: Boolean(esOpcionalAsignar),
            pax_opcional: paxOpcNum,
            pax_opcional_estudiantes: estNum,
            pax_opcional_padres: pdrNum,
            pax_opcional_guias: guiNum,
            horario: horarioAsignar ? horarioAsignar.trim() : null,
          });
          exitos += 1;
        } catch (err) {
          const detail = err.response?.data?.detail;
          const msg = typeof detail === "string" ? detail : (err.message || "Error al asignar");
          errores.push(`${g.grupoNombre || g.grupoId}: ${msg}`);
        }
      }
    }

    setGuardando(false);

    if (exitos > 0) {
      setFeedback({
        type: "success",
        text: `✅ ${exitos === 1 ? "Servicio asignado correctamente" : `Servicio asignado a ${exitos} grupos`}`,
      });
      setModalAsignarOpen(false);
      if (onRecargar) {
        await onRecargar();
      }
    }

    if (errores.length > 0) {
      alert("Hubo inconvenientes al asignar:\n" + errores.join("\n"));
    }
  };

  const eliminarAsignacion = async (entry) => {
    const confirmar = window.confirm(
      `¿Quitar la asignación de ${entry.label} para ${entry.group} (${entry.company})?`
    );
    if (!confirmar) return;

    try {
      if (entry.eventoIdNum) {
        await api.delete(`/calendario/grupo/${entry.grupoId}/asignar`, {
          data: {
            evento_id: entry.eventoIdNum,
            fecha: currentISO,
          },
        });
      } else if (entry.asignacionId) {
        await api.delete(`/calendario/asignacion/${entry.asignacionId}`);
      } else {
        alert("No se encontró el identificador de la asignación para eliminarla");
        return;
      }

      setFeedback({
        type: "success",
        text: `🗑️ Asignación eliminada de ${entry.group}`,
      });

      if (onRecargar) {
        await onRecargar();
      }
    } catch (err) {
      // Intentar fallback si falló con uno
      if (entry.asignacionId) {
        try {
          await api.delete(`/calendario/asignacion/${entry.asignacionId}`);
          setFeedback({
            type: "success",
            text: `🗑️ Asignación eliminada de ${entry.group}`,
          });
          if (onRecargar) await onRecargar();
          return;
        } catch (e2) {
          // Continuar con alert abajo
        }
      }
      const detail = err.response?.data?.detail;
      const msg = typeof detail === "string" ? detail : "Error al eliminar asignación";
      alert("Error: " + msg);
    }
  };

  // -------------------------------------------------------------
  // ACCIONES DE SERVICIO DEL DÍA (EVENTO GLOBAL)
  // -------------------------------------------------------------
  const abrirModalCrearServicio = () => {
    setServicioEditando(null);
    setEventoBaseId(eventosBase[0]?.id ? String(eventosBase[0].id) : "");
    setTipoAlcohol("sin");
    setTematicaId(tematicas[0]?.id ? String(tematicas[0].id) : "");
    setHorarioServicio("");
    setShowServicio("");
    setAnimadorServicio("");
    setModalServicioOpen(true);
  };

  const abrirModalEditarServicio = (evt) => {
    setServicioEditando(evt);
    setEventoBaseId(evt.eventoId ? String(evt.eventoId) : "");
    setTipoAlcohol(evt.esMixEvento ? "mix" : (evt.conAlcohol ? "con" : "sin"));
    setTematicaId(evt.tematicaId ? String(evt.tematicaId) : "");
    setHorarioServicio(evt.horario || "");
    setShowServicio(evt.show || "");
    setAnimadorServicio(evt.animador || "");
    setModalServicioOpen(true);
  };

  const guardarServicioGlobal = async () => {
    if (!eventoBaseId && !servicioEditando) {
      alert("Por favor seleccioná el tipo de servicio");
      return;
    }

    setGuardandoServicio(true);
    try {
      if (servicioEditando) {
        await api.put(`/calendario/fecha/${servicioEditando.fechaEventoId}`, {
          evento_id: Number(eventoBaseId || servicioEditando.eventoId),
          fecha_nueva: currentISO,
          con_alcohol: tipoAlcohol === "con" || tipoAlcohol === "mix",
          es_mix_evento: tipoAlcohol === "mix",
          tematica_id: tematicaId ? Number(tematicaId) : null,
          horario: horarioServicio ? horarioServicio.trim() : null,
          show: showServicio.trim() || null,
          animador: animadorServicio.trim() || null,
        });
        setFeedback({ type: "success", text: "✅ Servicio del día actualizado" });
      } else {
        await api.post("/eventos/fecha", {
          evento_id: Number(eventoBaseId),
          fecha: currentISO,
          con_alcohol: tipoAlcohol === "con" || tipoAlcohol === "mix",
          es_mix_evento: tipoAlcohol === "mix",
          tematica_id: tematicaId ? Number(tematicaId) : null,
          horario: horarioServicio ? horarioServicio.trim() : null,
          show: showServicio.trim() || null,
          animador: animadorServicio.trim() || null,
        });
        setFeedback({ type: "success", text: "✨ Servicio del día creado" });
      }

      setModalServicioOpen(false);
      if (onRecargar) await onRecargar();
    } catch (err) {
      const detail = err.response?.data?.detail;
      const msg = typeof detail === "string" ? detail : (err.message || "Error al guardar servicio");
      alert("Error: " + msg);
    } finally {
      setGuardandoServicio(false);
    }
  };

  const eliminarServicioGlobal = async () => {
    if (!servicioEditando) return;
    const confirmar = window.confirm(`¿Seguro que querés eliminar el servicio ${servicioEditando.title}?`);
    if (!confirmar) return;

    setGuardandoServicio(true);
    try {
      await api.delete(`/calendario/fecha/${servicioEditando.fechaEventoId}`);
      setFeedback({ type: "success", text: "🗑️ Servicio del día eliminado" });
      setModalServicioOpen(false);
      if (onRecargar) await onRecargar();
    } catch (err) {
      const detail = err.response?.data?.detail;
      const msg = typeof detail === "string" ? detail : "Error al eliminar servicio";
      alert("Error: " + msg);
    } finally {
      setGuardandoServicio(false);
    }
  };

  const gruposDeEmpresaActual = useMemo(() => {
    const emp = empresasDelDia.find(
      (e) => String(e.id || e.nombre) === String(empresaSeleccionada)
    );
    return emp ? emp.grupos : [];
  }, [empresasDelDia, empresaSeleccionada]);

  return (
    <div
      style={{
        padding: "14px 14px 36px",
        minHeight: 0,
        height: "100%",
        display: "flex",
        flexDirection: "column",
        gap: 16,
        overflowY: "auto",
        WebkitOverflowScrolling: "touch",
      }}
    >
      {/* Banner de Feedback flotante */}
      {feedback && (
        <div
          style={{
            position: "sticky",
            top: 0,
            zIndex: 999,
            padding: "10px 16px",
            borderRadius: 12,
            background: feedback.type === "success" ? "#10b981" : "#ef4444",
            color: "white",
            fontWeight: 700,
            fontSize: "0.9rem",
            boxShadow: "0 6px 16px rgba(0,0,0,0.18)",
            textAlign: "center",
          }}
        >
          {feedback.text}
        </div>
      )}

      {/* Header Hero del Día */}
      <header style={heroCardStyle}>
        <div style={{ opacity: 0.9, fontSize: "0.88rem", fontWeight: 600 }}>Calendario Diario</div>
        <h2 style={{ margin: "4px 0 0 0", fontSize: "1.45rem", fontWeight: 800 }}>{formatHuman(currentDate)}</h2>
        <div style={{ marginTop: 12 }}>
          <select
            value={currentMonthKey}
            onChange={handleMonthChange}
            style={{
              width: "100%",
              padding: "10px 12px",
              borderRadius: 12,
              border: "none",
              fontWeight: 700,
              fontSize: "0.95rem",
              color: "#0f172a",
              background: "white",
            }}
          >
            {monthOptions.map((opt) => (
              <option key={opt.key} value={opt.key}>{opt.label}</option>
            ))}
          </select>
        </div>
        <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
          <button style={heroBtnStyle} onClick={() => changeDay(-1)}>← Anterior</button>
          <button style={{ ...heroBtnStyle, background: "rgba(255,255,255,0.22)", fontWeight: 700 }} onClick={goToday}>Hoy</button>
          <button style={heroBtnStyle} onClick={() => changeDay(1)}>Siguiente →</button>
        </div>
      </header>

      {loading ? (
        <p style={{ textAlign: "center", color: "#475569", margin: "24px 0" }}>Cargando eventos…</p>
      ) : (
        <>
          {/* SECCIÓN 1: SERVICIOS DEL DÍA */}
          <section style={sectionCardStyle}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <h3 style={{ ...sectionTitleStyle, margin: 0 }}>Servicios del día</h3>
              {!readOnly && (
                <button
                  type="button"
                  onClick={abrirModalCrearServicio}
                  style={btnActionHeaderStyle}
                  title="Abrir o crear nuevo servicio para hoy"
                >
                  ➕ Abrir servicio
                </button>
              )}
            </div>

            {globalEvents.length === 0 ? (
              <p style={emptyMsgStyle}>No hay servicios creados para este día.</p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {globalEvents.map((evt) => (
                  <div
                    key={evt.id}
                    onClick={() => {
                      if (!readOnly) abrirModalEditarServicio(evt);
                    }}
                    style={{
                      borderRadius: 14,
                      padding: "12px 14px",
                      color: evt.esPrivado ? "#0f172a" : (evt.textColor || (evt.color === "yellow" ? "#0f172a" : "white")),
                      background: evt.color || "#0f172a",
                      boxShadow: "0 6px 18px rgba(15,23,42,0.14)",
                      cursor: !readOnly ? "pointer" : "default",
                      position: "relative",
                    }}
                  >
                    <div style={{ fontSize: "1rem", fontWeight: 700, display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 6 }}>
                      <span>{evt.title}</span>
                      <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                        {evt.horario && !evt.title.includes(evt.horario) && (
                          <span style={{ fontSize: "0.8rem", fontWeight: 700, background: "rgba(0,0,0,0.28)", color: "white", padding: "2px 8px", borderRadius: 6, whiteSpace: "nowrap" }}>
                            ⏰ {evt.horario}
                          </span>
                        )}
                        {!readOnly && (
                          <span style={{ fontSize: "0.75rem", background: "rgba(255,255,255,0.25)", color: "white", padding: "2px 6px", borderRadius: 6 }}>
                            ✏️
                          </span>
                        )}
                      </div>
                    </div>

                    {evt.tematica && <div style={{ marginTop: 2, fontSize: "0.85rem", opacity: 0.95 }}>{evt.tematica}</div>}

                    {(evt.show || evt.animador || evt.cantidadCajas != null || evt.cantidadSeguridad != null || evt.cantidadLimpieza != null || evt.cantidadAmbulancias != null) && (
                      <div style={{ marginTop: 6, fontSize: "0.78rem", background: "rgba(0,0,0,0.28)", padding: "3px 8px", borderRadius: 6, display: "inline-flex", gap: 8, flexWrap: "wrap" }}>
                        {evt.show && <span>🎤 Show: <b>{evt.show}</b></span>}
                        {evt.animador && <span>🎧 Animador: <b>{evt.animador}</b></span>}
                        {evt.cantidadCajas != null && <span>💵 Cajas: <b>{evt.cantidadCajas}</b></span>}
                        {evt.cantidadSeguridad != null && <span>🛡️ Seg.: <b>{evt.cantidadSeguridad}</b></span>}
                        {evt.cantidadLimpieza != null && <span>🧹 Limp.: <b>{evt.cantidadLimpieza}</b></span>}
                        {evt.cantidadAmbulancias != null && <span>🚑 Amb.: <b>{evt.cantidadAmbulancias}</b></span>}
                      </div>
                    )}

                    <div style={{ marginTop: 6, fontSize: "0.82rem", opacity: 0.9 }}>
                      {evt.ocupacion != null && evt.capacidad != null && (
                        <span>Capacidad {evt.ocupacion}/{evt.capacidad}</span>
                      )}
                      {evt.esMixEvento ? (
                        <span style={{ marginLeft: 10 }}>🍊 Mix (pulsera)</span>
                      ) : evt.conAlcohol ? (
                        <span style={{ marginLeft: 10 }}>🥂 Con alcohol</span>
                      ) : evt.tipo === "DISCO" ? (
                        <span style={{ marginLeft: 10 }}>🥤 Sin alcohol</span>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* SECCIÓN 2: GRUPOS Y ASIGNACIONES */}
          <section style={sectionCardStyle}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12, flexWrap: "wrap", gap: 8 }}>
              <div>
                <h3 style={{ ...sectionTitleStyle, margin: 0 }}>Grupos del día</h3>
                <span style={{ fontSize: "0.8rem", color: "#64748b" }}>
                  {empresasDelDia.length} empresa{empresasDelDia.length !== 1 ? "s" : ""} • {groupEntries.length} grupo{groupEntries.length !== 1 ? "s" : ""}
                </span>
              </div>
              {!readOnly && (
                <button
                  type="button"
                  onClick={abrirModalAsignarGeneral}
                  style={btnActionPrimaryHeaderStyle}
                  title="Asignar servicio a una empresa o grupo"
                >
                  ⚡ Asignar a empresa
                </button>
              )}
            </div>

            {groupEntries.length === 0 ? (
              <p style={emptyMsgStyle}>No hay grupos alojados en esta fecha.</p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {groupEntries.map((entry) => {
                  const tieneAsignacion = entry.tipo === "asignacion";
                  return (
                    <div
                      key={entry.id}
                      style={{
                        borderRadius: 14,
                        padding: "12px 14px",
                        background: "white",
                        borderLeft: `5px solid ${tieneAsignacion ? entry.color || "#0ea5e9" : "#cbd5e1"}`,
                        boxShadow: "0 4px 14px rgba(15,23,42,0.06)",
                        display: "flex",
                        flexDirection: "column",
                        gap: 8,
                      }}
                    >
                      {/* Fila superior: Empresa y PAX */}
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <span style={{ color: "#0369a1", fontSize: "0.82rem", fontWeight: 700, background: "#f0f9ff", padding: "3px 8px", borderRadius: 6 }}>
                          🏢 {entry.company}
                        </span>
                        {entry.pax != null && (
                          <span style={{
                            background: "#f1f5f9",
                            color: "#475569",
                            fontWeight: 700,
                            fontSize: "0.8rem",
                            padding: "3px 8px",
                            borderRadius: 8,
                          }}>
                            {entry.pax} <span style={{ opacity: 0.7, fontSize: "0.72rem" }}>PAX</span>
                          </span>
                        )}
                      </div>

                      {/* Fila central: Nombre de Grupo */}
                      <div style={{ fontWeight: 700, fontSize: "1rem", color: "#0f172a", lineHeight: 1.25 }}>
                        {entry.group}
                      </div>

                      {/* Estado o Servicio Asignado */}
                      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 6, marginTop: 2 }}>
                        {tieneAsignacion ? (
                          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                            <span style={{
                              fontWeight: 700,
                              fontSize: "0.88rem",
                              color: "#0f172a",
                              background: "#f8fafc",
                              border: "1px solid #e2e8f0",
                              padding: "4px 8px",
                              borderRadius: 6,
                            }}>
                              🎉 {entry.label}
                            </span>
                            {entry.esOpcional && (
                              <span style={{
                                fontSize: "0.75rem",
                                fontWeight: 700,
                                color: "#b45309",
                                background: "#fef3c7",
                                padding: "2px 6px",
                                borderRadius: 4,
                              }}>
                                🌟 Opcional {entry.paxOpcionalEstudiantes != null
                                  ? `(${entry.paxOpcionalEstudiantes}P/${entry.paxOpcionalPadres ?? 0}A/${entry.paxOpcionalGuias ?? 0}G)`
                                  : (entry.paxOpcional ? `(${entry.paxOpcional}p)` : "")}
                              </span>
                            )}
                          </div>
                        ) : (
                          <span style={{ fontSize: "0.85rem", color: "#94a3b8", fontStyle: "italic" }}>
                            ⚪ Sin actividad programada
                          </span>
                        )}
                      </div>

                      {/* Botones de acción para admin */}
                      {!readOnly && (
                        <div style={{ display: "flex", gap: 8, marginTop: 4, paddingTop: 8, borderTop: "1px solid #f1f5f9" }}>
                          {tieneAsignacion ? (
                            <>
                              <button
                                type="button"
                                onClick={() => abrirModalModificarAsignacion(entry)}
                                style={btnSmallStyle}
                              >
                                ✏️ Cambiar
                              </button>
                              <button
                                type="button"
                                onClick={() => eliminarAsignacion(entry)}
                                style={btnSmallDangerStyle}
                              >
                                🗑️ Quitar
                              </button>
                              <button
                                type="button"
                                onClick={() => abrirModalAsignarGrupo(entry)}
                                style={{ ...btnSmallStyle, background: "#f0fdf4", color: "#166534", border: "1px solid #bbf7d0" }}
                                title="Sumar otro servicio a este grupo en la misma fecha"
                              >
                                ➕ Sumar otro
                              </button>
                            </>
                          ) : (
                            <button
                              type="button"
                              onClick={() => abrirModalAsignarGrupo(entry)}
                              style={btnAssignGroupStyle}
                            >
                              ⚡ Asignar servicio
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </>
      )}

      {/* ===============================================================
          MODAL 1: ASIGNAR SERVICIO A EMPRESA / GRUPO
          =============================================================== */}
      {!readOnly && modalAsignarOpen && (
        <div
          className="modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) setModalAsignarOpen(false);
          }}
          style={modalOverlayStyle}
        >
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
            style={modalContainerStyle}
          >
            {/* Header del Modal */}
            <div style={modalHeaderStyle}>
              <div>
                <span style={badgeTopStyle}>Asignación de Servicio</span>
                <h3 style={{ margin: "4px 0 0", fontSize: "1.15rem", fontWeight: 800, color: "#0f172a" }}>
                  Asignar a Empresa / Grupo
                </h3>
                <div style={{ fontSize: "0.82rem", color: "#64748b", marginTop: 2 }}>
                  📅 {formatHuman(currentDate)}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setModalAsignarOpen(false)}
                style={closeBtnStyle}
                aria-label="Cerrar"
              >
                ✕
              </button>
            </div>

            {/* Cuerpo del Formulario */}
            <div style={modalBodyStyle}>
              {/* Selección de Empresa */}
              <div style={formGroupStyle}>
                <label style={labelStyle}>🏢 Empresa:</label>
                <select
                  value={empresaSeleccionada}
                  onChange={(e) => {
                    setEmpresaSeleccionada(e.target.value);
                    setGrupoSeleccionado("todos");
                  }}
                  style={inputStyle}
                >
                  <option value="">— Seleccionar empresa —</option>
                  {empresasDelDia.map((emp) => (
                    <option key={String(emp.id || emp.nombre)} value={String(emp.id || emp.nombre)}>
                      {emp.nombre} ({emp.grupos.length} grupo{emp.grupos.length !== 1 ? "s" : ""})
                    </option>
                  ))}
                </select>
              </div>

              {/* Selección de Grupo */}
              <div style={formGroupStyle}>
                <label style={labelStyle}>👥 Grupo destino:</label>
                <select
                  value={grupoSeleccionado}
                  onChange={(e) => setGrupoSeleccionado(e.target.value)}
                  style={inputStyle}
                  disabled={!empresaSeleccionada}
                >
                  <option value="todos">
                    🌟 Asignar a TODOS los grupos de la empresa ({gruposDeEmpresaActual.length})
                  </option>
                  {gruposDeEmpresaActual.map((g) => (
                    <option key={String(g.grupoId)} value={String(g.grupoId)}>
                      {g.grupoNombre} {g.pax != null ? `(${g.pax} PAX)` : ""}
                    </option>
                  ))}
                </select>
                {grupoSeleccionado === "todos" && gruposDeEmpresaActual.length > 1 && (
                  <small style={{ color: "#0369a1", fontSize: "0.78rem", fontWeight: 600, marginTop: 4, display: "block" }}>
                    💡 Se asignará el servicio a los {gruposDeEmpresaActual.length} grupos de la empresa presentes hoy.
                  </small>
                )}
              </div>

              {/* Selección de Servicio */}
              <div style={formGroupStyle}>
                <label style={labelStyle}>🎉 Servicio a asignar:</label>
                <select
                  value={servicioSeleccionado}
                  onChange={(e) => handleServicioChange(e.target.value)}
                  style={inputStyle}
                >
                  <option value="">— Seleccionar servicio —</option>

                  {globalEvents.length > 0 && (
                    <optgroup label="✨ Eventos ya abiertos en esta fecha">
                      {globalEvents.map((g) => (
                        <option key={`g-${g.fechaEventoId || g.eventoId}`} value={String(g.fechaEventoId || g.eventoId)}>
                          {g.title} {g.horario ? `(${g.horario})` : ""} {g.tematica ? `[${g.tematica}]` : ""}
                        </option>
                      ))}
                    </optgroup>
                  )}

                  {eventosBase.length > 0 && (
                    <optgroup label="📋 Catálogo general de servicios (Crear / Asignar)">
                      {eventosBase.map((ev) => (
                        <option key={`b-${ev.id}`} value={String(ev.id)}>
                          {ev.nombre} ({ev.tipo})
                        </option>
                      ))}
                    </optgroup>
                  )}
                </select>
              </div>

              {/* Horario */}
              <div style={formGroupStyle}>
                <label style={labelStyle}>⏰ Horario (opcional):</label>
                <input
                  type="text"
                  placeholder="ej: 23:30hs o 16:00"
                  value={horarioAsignar}
                  onChange={(e) => setHorarioAsignar(e.target.value)}
                  style={inputStyle}
                />
              </div>

              {/* Opcional vendida */}
              <div style={{ background: "#fefce8", border: "1px solid #fef08a", borderRadius: 10, padding: 12 }}>
                <label style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700, fontSize: "0.88rem", color: "#854d0e", cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={esOpcionalAsignar}
                    onChange={(e) => setEsOpcionalAsignar(e.target.checked)}
                  />
                  🌟 Marcar como Opcional vendida
                </label>
                <small style={{ display: "block", color: "#a16207", fontSize: "0.78rem", marginTop: 4 }}>
                  Genera el voucher con el conteo de PAX indicado y se reflejará en finanzas.
                </small>

                {esOpcionalAsignar && (() => {
                  const evG = globalEvents.find(
                    (g) => String(g.fechaEventoId) === String(servicioSeleccionado) || String(g.eventoId) === String(servicioSeleccionado)
                  );
                  const evB = eventosBase.find((e) => String(e.id) === String(servicioSeleccionado));
                  const tipoSel = String(evG?.tipo || evB?.tipo || "").toUpperCase();
                  if (tipoSel === "DISCO") {
                    const totMob = (parseInt(paxOpcEstudiantes || "0", 10) || 0) + (parseInt(paxOpcPadres || "0", 10) || 0) + (parseInt(paxOpcGuias || "0", 10) || 0);
                    return (
                      <div style={{ marginTop: 8 }}>
                        <label style={{ fontSize: "0.8rem", fontWeight: 700, color: "#7c2d12", display: "block", marginBottom: 6 }}>
                          🎟️ Composición venta opcional (Disco):
                        </label>
                        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
                          <div>
                            <label style={{ fontSize: "0.72rem", fontWeight: 700, color: "#7c2d12" }}>PAX</label>
                            <input
                              type="number"
                              min="0"
                              placeholder="0"
                              value={paxOpcEstudiantes}
                              onChange={(e) => setPaxOpcEstudiantes(e.target.value)}
                              style={{ ...inputStyle, marginTop: 2, textAlign: "center" }}
                            />
                          </div>
                          <div>
                            <label style={{ fontSize: "0.72rem", fontWeight: 700, color: "#7c2d12" }}>Acompañantes</label>
                            <input
                              type="number"
                              min="0"
                              placeholder="0"
                              value={paxOpcPadres}
                              onChange={(e) => setPaxOpcPadres(e.target.value)}
                              style={{ ...inputStyle, marginTop: 2, textAlign: "center" }}
                            />
                          </div>
                          <div>
                            <label style={{ fontSize: "0.72rem", fontWeight: 700, color: "#7c2d12" }}>Guías / Staff</label>
                            <input
                              type="number"
                              min="0"
                              placeholder="0"
                              value={paxOpcGuias}
                              onChange={(e) => setPaxOpcGuias(e.target.value)}
                              style={{ ...inputStyle, marginTop: 2, textAlign: "center" }}
                            />
                          </div>
                        </div>
                        <small style={{ display: "block", marginTop: 4, color: "#9a3412", fontWeight: 700 }}>
                          Total: {totMob} PAX (con liberación según convenio)
                        </small>
                      </div>
                    );
                  }
                  return (
                    <div style={{ marginTop: 8 }}>
                      <label style={{ fontSize: "0.8rem", fontWeight: 700, color: "#7c2d12" }}>
                        🎟️ ¿Cuántos PAX compraron este opcional?
                      </label>
                      <input
                        type="number"
                        min="1"
                        placeholder="ej: 40"
                        value={paxOpcionalAsignar}
                        onChange={(e) => setPaxOpcionalAsignar(e.target.value)}
                        style={{ ...inputStyle, marginTop: 4, width: "120px" }}
                      />
                    </div>
                  );
                })()}
              </div>
            </div>

            {/* Footer con Acciones */}
            <div style={modalFooterStyle}>
              <button
                type="button"
                onClick={() => setModalAsignarOpen(false)}
                style={btnCancelModalStyle}
                disabled={guardando}
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={guardarAsignacion}
                style={btnSaveModalStyle}
                disabled={guardando}
              >
                {guardando ? "Asignando..." : "💾 Asignar Servicio"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ===============================================================
          MODAL 2: CREAR O EDITAR SERVICIO DEL DÍA (EVENTO GLOBAL)
          =============================================================== */}
      {!readOnly && modalServicioOpen && (
        <div
          className="modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) setModalServicioOpen(false);
          }}
          style={modalOverlayStyle}
        >
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
            style={modalContainerStyle}
          >
            {/* Header del Modal */}
            <div style={modalHeaderStyle}>
              <div>
                <span style={badgeTopStyle}>Servicio Global</span>
                <h3 style={{ margin: "4px 0 0", fontSize: "1.15rem", fontWeight: 800, color: "#0f172a" }}>
                  {servicioEditando ? "Modificar Servicio del Día" : "Abrir Nuevo Servicio del Día"}
                </h3>
                <div style={{ fontSize: "0.82rem", color: "#64748b", marginTop: 2 }}>
                  📅 {formatHuman(currentDate)}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setModalServicioOpen(false)}
                style={closeBtnStyle}
                aria-label="Cerrar"
              >
                ✕
              </button>
            </div>

            {/* Cuerpo del Formulario */}
            <div style={modalBodyStyle}>
              <div style={formGroupStyle}>
                <label style={labelStyle}>🎉 Tipo de servicio:</label>
                <select
                  value={eventoBaseId}
                  onChange={(e) => setEventoBaseId(e.target.value)}
                  style={inputStyle}
                  disabled={Boolean(servicioEditando)}
                >
                  <option value="">— Seleccionar —</option>
                  {eventosBase.map((ev) => (
                    <option key={ev.id} value={String(ev.id)}>
                      {ev.nombre} ({ev.tipo})
                    </option>
                  ))}
                </select>
              </div>

              {/* Modalidad de alcohol para discos */}
              <div style={formGroupStyle}>
                <label style={labelStyle}>🍹 Modalidad / Alcohol:</label>
                <select
                  value={tipoAlcohol}
                  onChange={(e) => setTipoAlcohol(e.target.value)}
                  style={inputStyle}
                >
                  <option value="sin">🥤 Sin alcohol</option>
                  <option value="con">🥂 Con alcohol</option>
                  <option value="mix">🍊 Mix (Pulsera)</option>
                </select>
              </div>

              {/* Temática */}
              {tematicas.length > 0 && (
                <div style={formGroupStyle}>
                  <label style={labelStyle}>🎨 Temática (opcional):</label>
                  <select
                    value={tematicaId}
                    onChange={(e) => setTematicaId(e.target.value)}
                    style={inputStyle}
                  >
                    <option value="">— Ninguna / Estándar —</option>
                    {tematicas.map((t) => (
                      <option key={t.id} value={String(t.id)}>
                        {t.nombre}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              {/* Horario */}
              <div style={formGroupStyle}>
                <label style={labelStyle}>⏰ Horario:</label>
                <input
                  type="text"
                  placeholder="ej: 23:00hs o 15:30"
                  value={horarioServicio}
                  onChange={(e) => setHorarioServicio(e.target.value)}
                  style={inputStyle}
                />
              </div>

              {/* Show y Animador */}
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div style={formGroupStyle}>
                  <label style={labelStyle}>🎤 Show:</label>
                  <input
                    type="text"
                    placeholder="ej: Robot LED"
                    value={showServicio}
                    onChange={(e) => setShowServicio(e.target.value)}
                    style={inputStyle}
                  />
                </div>
                <div style={formGroupStyle}>
                  <label style={labelStyle}>🎧 Animador / DJ:</label>
                  <input
                    type="text"
                    placeholder="ej: DJ Tomás"
                    value={animadorServicio}
                    onChange={(e) => setAnimadorServicio(e.target.value)}
                    style={inputStyle}
                  />
                </div>
              </div>
            </div>

            {/* Footer con Acciones */}
            <div style={modalFooterStyle}>
              {servicioEditando ? (
                <button
                  type="button"
                  onClick={eliminarServicioGlobal}
                  style={btnDeleteModalStyle}
                  disabled={guardandoServicio}
                >
                  🗑️ Eliminar
                </button>
              ) : (
                <div />
              )}
              <div style={{ display: "flex", gap: 8 }}>
                <button
                  type="button"
                  onClick={() => setModalServicioOpen(false)}
                  style={btnCancelModalStyle}
                  disabled={guardandoServicio}
                >
                  Cancelar
                </button>
                <button
                  type="button"
                  onClick={guardarServicioGlobal}
                  style={btnSaveModalStyle}
                  disabled={guardandoServicio}
                >
                  {guardandoServicio ? "Guardando..." : "💾 Guardar"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

// -------------------------------------------------------------
// ESTILOS INLINE (Móvil optimizado)
// -------------------------------------------------------------
const heroCardStyle = {
  background: "linear-gradient(135deg, #0ea5e9, #4338ca)",
  borderRadius: 20,
  padding: 16,
  color: "white",
  boxShadow: "0 14px 35px rgba(15,23,42,0.25)",
};

const heroBtnStyle = {
  flex: 1,
  border: "none",
  borderRadius: 999,
  padding: "9px 10px",
  background: "rgba(255,255,255,0.2)",
  color: "white",
  fontSize: "0.82rem",
  fontWeight: 600,
  cursor: "pointer",
};

const sectionCardStyle = {
  background: "#f8fafc",
  borderRadius: 18,
  padding: 14,
  boxShadow: "inset 0 1px 0 rgba(255,255,255,0.6)",
};

const sectionTitleStyle = {
  margin: "0 0 10px 0",
  fontSize: "1.1rem",
  fontWeight: 800,
  color: "#0f172a",
};

const emptyMsgStyle = {
  margin: 0,
  padding: 16,
  borderRadius: 14,
  background: "white",
  color: "#94a3b8",
  textAlign: "center",
  fontSize: "0.88rem",
};

const btnActionHeaderStyle = {
  border: "none",
  background: "#e0f2fe",
  color: "#0369a1",
  fontWeight: 700,
  fontSize: "0.78rem",
  padding: "6px 10px",
  borderRadius: 8,
  cursor: "pointer",
};

const btnActionPrimaryHeaderStyle = {
  border: "none",
  background: "#0ea5e9",
  color: "white",
  fontWeight: 700,
  fontSize: "0.8rem",
  padding: "7px 12px",
  borderRadius: 8,
  cursor: "pointer",
  boxShadow: "0 2px 6px rgba(14,165,233,0.3)",
};

const btnSmallStyle = {
  border: "1px solid #cbd5e1",
  background: "#f8fafc",
  color: "#334155",
  fontWeight: 600,
  fontSize: "0.78rem",
  padding: "5px 10px",
  borderRadius: 6,
  cursor: "pointer",
};

const btnSmallDangerStyle = {
  border: "1px solid #fecaca",
  background: "#fef2f2",
  color: "#b91c1c",
  fontWeight: 600,
  fontSize: "0.78rem",
  padding: "5px 10px",
  borderRadius: 6,
  cursor: "pointer",
};

const btnAssignGroupStyle = {
  width: "100%",
  border: "none",
  background: "#0ea5e9",
  color: "white",
  fontWeight: 700,
  fontSize: "0.85rem",
  padding: "8px 12px",
  borderRadius: 8,
  cursor: "pointer",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  gap: 6,
  boxShadow: "0 2px 6px rgba(14,165,233,0.25)",
};

// Modales
const modalOverlayStyle = {
  position: "fixed",
  inset: 0,
  background: "rgba(15, 23, 42, 0.65)",
  backdropFilter: "blur(4px)",
  WebkitBackdropFilter: "blur(4px)",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  zIndex: 9999,
  padding: "16px",
};

const modalContainerStyle = {
  background: "white",
  borderRadius: 20,
  width: "100%",
  maxWidth: 480,
  maxHeight: "90vh",
  display: "flex",
  flexDirection: "column",
  overflow: "hidden",
  boxShadow: "0 20px 45px rgba(0,0,0,0.25)",
};

const modalHeaderStyle = {
  padding: "16px 18px",
  borderBottom: "1px solid #e2e8f0",
  display: "flex",
  justifyContent: "space-between",
  alignItems: "flex-start",
};

const badgeTopStyle = {
  fontSize: "0.72rem",
  fontWeight: 700,
  textTransform: "uppercase",
  color: "#0ea5e9",
  letterSpacing: "0.5px",
};

const closeBtnStyle = {
  border: "none",
  background: "#f1f5f9",
  color: "#64748b",
  fontSize: "1rem",
  fontWeight: 700,
  width: 32,
  height: 32,
  borderRadius: "50%",
  cursor: "pointer",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
};

const modalBodyStyle = {
  padding: "16px 18px",
  overflowY: "auto",
  display: "flex",
  flexDirection: "column",
  gap: 14,
};

const formGroupStyle = {
  display: "flex",
  flexDirection: "column",
  gap: 6,
};

const labelStyle = {
  fontSize: "0.85rem",
  fontWeight: 700,
  color: "#1e293b",
};

const inputStyle = {
  padding: "9px 12px",
  borderRadius: 8,
  border: "1px solid #cbd5e1",
  fontSize: "0.92rem",
  color: "#0f172a",
  background: "white",
  outline: "none",
  width: "100%",
  boxSizing: "border-box",
};

const modalFooterStyle = {
  padding: "14px 18px",
  borderTop: "1px solid #e2e8f0",
  display: "flex",
  justifyContent: "space-between",
  alignItems: "center",
  background: "#f8fafc",
};

const btnSaveModalStyle = {
  border: "none",
  background: "#0ea5e9",
  color: "white",
  fontWeight: 700,
  fontSize: "0.9rem",
  padding: "10px 16px",
  borderRadius: 8,
  cursor: "pointer",
  boxShadow: "0 2px 8px rgba(14,165,233,0.35)",
};

const btnCancelModalStyle = {
  border: "1px solid #cbd5e1",
  background: "white",
  color: "#475569",
  fontWeight: 600,
  fontSize: "0.9rem",
  padding: "9px 14px",
  borderRadius: 8,
  cursor: "pointer",
};

const btnDeleteModalStyle = {
  border: "1px solid #fecaca",
  background: "#fef2f2",
  color: "#dc2626",
  fontWeight: 700,
  fontSize: "0.85rem",
  padding: "9px 14px",
  borderRadius: 8,
  cursor: "pointer",
};

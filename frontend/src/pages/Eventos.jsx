import { useState, useEffect } from "react";
import api from "../api";

export default function Eventos() {
  const [nombre, setNombre] = useState("");
  const [tipo, setTipo] = useState("DISCO");
  const [capacidad, setCapacidad] = useState(0);
  const [complejo, setComplejo] = useState("");
  const [ubicacion, setUbicacion] = useState("");
  const [mapsUrl, setMapsUrl] = useState("");
  const [lista, setLista] = useState([]);
  const [editId, setEditId] = useState(null);
  const [editNombre, setEditNombre] = useState("");
  const [editCapacidad, setEditCapacidad] = useState(0);
  const [editComplejo, setEditComplejo] = useState("");
  const [editUbicacion, setEditUbicacion] = useState("");
  const [editMapsUrl, setEditMapsUrl] = useState("");

  useEffect(() => {
    cargar();
  }, []);

  async function cargar() {
    const res = await api.get("/eventos/");
    setLista(res.data);
  }

  async function crear() {
    if (!nombre.trim()) {
      alert("El nombre no puede estar vacío");
      return;
    }
    await api.post("/eventos/", {
      nombre: nombre.trim(),
      tipo,
      capacidad_maxima: Number(capacidad),
      complejo: complejo.trim() || null,
      ubicacion: ubicacion.trim() || null,
      maps_url: mapsUrl.trim() || null,
    });
    setNombre("");
    setCapacidad(0);
    setComplejo("");
    setUbicacion("");
    setMapsUrl("");
    alert("Evento creado");
    cargar();
  }

  async function eliminar(id) {
    if (!window.confirm("¿Seguro de eliminar? Se borrarán todas las fechas y asignaciones de este evento.")) return;
    try {
      await api.delete(`/eventos/${id}`);
      cargar();
    } catch (e) {
      alert("Error al eliminar");
    }
  }

  async function guardarEdicion(id) {
    if (!editNombre.trim()) {
      alert("El nombre no puede estar vacío");
      return;
    }
    try {
      await api.put(`/eventos/${id}`, {
        nombre: editNombre.trim(),
        capacidad_maxima: Number(editCapacidad),
        complejo: editComplejo.trim() || null,
        ubicacion: editUbicacion.trim() || null,
        maps_url: editMapsUrl.trim() || null,
      });
      setEditId(null);
      setEditNombre("");
      setEditCapacidad(0);
      setEditComplejo("");
      setEditUbicacion("");
      setEditMapsUrl("");
      cargar();
    } catch (e) {
      alert("Error al actualizar evento");
    }
  }

  function getMapsHref(ev) {
    const rawMaps = (ev.maps_url || "").trim();
    if (rawMaps && /^https?:\/\//i.test(rawMaps)) return rawMaps;
    const rawUbic = (ev.ubicacion || "").trim();
    if (rawUbic && /^https?:\/\//i.test(rawUbic)) return rawUbic;
    const query = [ev.complejo, rawUbic].filter(Boolean).join(", ");
    if (!query) return null;
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;
  }

  return (
    <div style={{ padding: "32px 24px", maxWidth: "1150px" }}>
      <h2>Crear Evento / Complejo / Actividad</h2>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
        <input
          placeholder="Nombre (ej: Eclipse, Zacarias)"
          value={nombre}
          onChange={(e) => setNombre(e.target.value)}
          style={{ padding: "6px 10px" }}
        />

        <select value={tipo} onChange={(e) => setTipo(e.target.value)} style={{ padding: "6px 10px" }}>
          <option value="DISCO">Disco</option>
          <option value="ZACARIAS">Zacarias</option>
          <option value="POOL">Cascata / Pool</option>
          <option value="MULTIPARQUE">Multiparque</option>
          <option value="PARADOR">Parador</option>
          <option value="CABRAL">Cabral</option>
          <option value="HIELO">Bar de Hielo</option>
          <option value="CENA">Cena de Velas</option>
          <option value="CAMPAMENTO">Campamento Americano</option>
          <option value="BIENVENIDA">Bienvenida</option>
          <option value="SURF">Surf</option>
          <option value="UNIPRAIAS">Parque Unipraias</option>
          <option value="BETO">Beto Carrero</option>
          <option value="BARCO">Barco Pirata 🏴‍☠️</option>
          <option value="CRISTO">Cristo Luz</option>
          <option value="PARQUE">Parque (deprecated)</option>
          <option value="SUNSET">Sunset (deprecated)</option>
        </select>

        <input
          placeholder="Complejo / Lugar (ej: Greenvalley)"
          value={complejo}
          onChange={(e) => setComplejo(e.target.value)}
          style={{ padding: "6px 10px", minWidth: 190 }}
        />

        <input
          placeholder="Dirección / Ubicación (para el QR)"
          value={ubicacion}
          onChange={(e) => setUbicacion(e.target.value)}
          style={{ padding: "6px 10px", minWidth: 230 }}
        />

        <input
          placeholder="Link Google Maps (opcional)"
          value={mapsUrl}
          onChange={(e) => setMapsUrl(e.target.value)}
          style={{ padding: "6px 10px", minWidth: 220 }}
        />

        <input
          type="number"
          placeholder="Capacidad"
          value={capacidad || ""}
          onChange={(e) => setCapacidad(e.target.value)}
          style={{ padding: "6px 10px", width: 100 }}
        />

        <button onClick={crear} style={{ padding: "7px 14px", cursor: "pointer" }}>Crear</button>
      </div>

      <p style={{ color: "#64748b", fontSize: "0.85rem", margin: "0 0 24px" }}>
        La ubicación y el link de Google Maps que cargues acá aparecerán automáticamente en todos los códigos QR y vouchers de este complejo o actividad.
      </p>

      <div>
        <h3>Listado de Eventos</h3>
        <div style={{ overflowX: "auto" }}>
          <table border="1" cellPadding="8" style={{ borderCollapse: "collapse", width: "100%", fontSize: "0.9rem" }}>
            <thead>
              <tr>
                <th>ID</th>
                <th>Nombre</th>
                <th>Tipo</th>
                <th>Complejo / Lugar</th>
                <th>Dirección / Ubicación</th>
                <th>Google Maps</th>
                <th>Capacidad</th>
                <th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              {lista.map((ev) => {
                const mapsHref = getMapsHref(ev);
                return (
                  <tr key={ev.id}>
                    <td>{ev.id}</td>
                    <td>
                      {editId === ev.id ? (
                        <input
                          type="text"
                          value={editNombre}
                          onChange={(e) => setEditNombre(e.target.value)}
                          style={{ width: "100%", minWidth: 120, boxSizing: "border-box" }}
                          placeholder="Nombre del evento"
                        />
                      ) : (
                        ev.nombre
                      )}
                    </td>
                    <td>{ev.tipo}</td>
                    <td>
                      {editId === ev.id ? (
                        <input
                          placeholder="Complejo / Lugar"
                          value={editComplejo}
                          onChange={(e) => setEditComplejo(e.target.value)}
                          style={{ width: "100%", minWidth: 130, boxSizing: "border-box" }}
                        />
                      ) : (
                        ev.complejo || "—"
                      )}
                    </td>
                    <td>
                      {editId === ev.id ? (
                        <input
                          placeholder="Dirección / Ubicación"
                          value={editUbicacion}
                          onChange={(e) => setEditUbicacion(e.target.value)}
                          style={{ width: "100%", minWidth: 180, boxSizing: "border-box" }}
                        />
                      ) : (
                        ev.ubicacion || "—"
                      )}
                    </td>
                    <td>
                      {editId === ev.id ? (
                        <input
                          placeholder="https://maps.app.goo.gl/..."
                          value={editMapsUrl}
                          onChange={(e) => setEditMapsUrl(e.target.value)}
                          style={{ width: "100%", minWidth: 170, boxSizing: "border-box" }}
                        />
                      ) : mapsHref ? (
                        <a href={mapsHref} target="_blank" rel="noopener noreferrer" style={{ color: "#2563eb", fontWeight: 600 }}>
                          📍 Ver Maps
                        </a>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>
                      {editId === ev.id ? (
                        <input
                          type="number"
                          value={editCapacidad}
                          onChange={(e) => setEditCapacidad(e.target.value)}
                          style={{ width: 80 }}
                        />
                      ) : (
                        ev.capacidad_maxima
                      )}
                    </td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      {editId === ev.id ? (
                        <>
                          <button onClick={() => guardarEdicion(ev.id)}>Guardar</button>
                          <button
                            onClick={() => {
                              setEditId(null);
                              setEditNombre("");
                              setEditCapacidad(0);
                              setEditComplejo("");
                              setEditUbicacion("");
                              setEditMapsUrl("");
                            }}
                            style={{ marginLeft: 6 }}
                          >
                            Cancelar
                          </button>
                        </>
                      ) : (
                        <button
                          onClick={() => {
                            setEditId(ev.id);
                            setEditNombre(ev.nombre || "");
                            setEditCapacidad(ev.capacidad_maxima);
                            setEditComplejo(ev.complejo || "");
                            setEditUbicacion(ev.ubicacion || "");
                            setEditMapsUrl(ev.maps_url || "");
                          }}
                        >
                          Editar
                        </button>
                      )}
                      <button style={{ background: "red", color: "white", marginLeft: 6 }} onClick={() => eliminar(ev.id)}>
                        Eliminar
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

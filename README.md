# 🌐 WorkSphere — Sistema de Gestión Empresarial (Parte 4 — COMPLETA)

Aplicación monolítica desarrollada con **Flask + Application Factory implícito
en app.py único** (módulos separados lógicamente por comentarios),
**Flask-SQLAlchemy** como ORM y **Jinja2** para las plantillas.

Esta es la entrega final del proyecto. Incluye TODOS los módulos de las
Partes 1, 2, 3 y 4, en un solo `app.py` ejecutable.

## 🆕 Módulos nuevos en la Parte 4

8. **Encuestas** — Creación de encuestas dinámicas (preguntas de escala
   1-5 o texto libre) asignadas a un equipo o globales, con notificación
   automática por email a los miembros del equipo al publicarse,
   panel de resultados con promedios y distribución de respuestas
   para administradores, y control de activar/desactivar encuesta.

9. **Diagrama de Gantt** — Visualización de la planificación de cada
   proyecto mediante un gráfico de barras horizontal (Chart.js) que
   muestra el inicio, duración y estado de cada tarea respecto a la
   línea de tiempo del proyecto.

10. **Búsqueda Global (solo SuperAdmin)** — Buscador unificado que
    consulta simultáneamente usuarios, tareas, proyectos, equipos,
    cursos, encuestas y documentos por coincidencia parcial de texto,
    restringido exclusivamente al rol SuperAdmin.

11. **Auditoría del sistema (solo SuperAdmin)** — Registro automático
    (`AuditLog`) de las acciones relevantes del sistema (creación de
    tareas, proyectos, equipos, cursos, encuestas, evaluaciones,
    inicios/cierres de sesión, etc.) con usuario, fecha/hora, módulo,
    descripción e IP. Incluye filtros por módulo y por usuario.

## 🚀 Instalación y ejecución

```
pip install -r requirements.txt
python app.py
```

Abrir: **http://127.0.0.1:5000**

## 🔑 Cuentas de demostración

| Rol        | Email              | Contraseña |
|------------|--------------------|------------|
| SuperAdmin | superadmin@ws.com  | super123   |
| Admin      | admin@ws.com       | admin123   |
| Usuario    | juan@ws.com        | user123    |
| Usuario    | maria@ws.com       | user123    |

`juan` ya está inscrito en el curso demo "Introducción a Flask".
La encuesta demo "Satisfacción del equipo Q1 2026" ya tiene preguntas
listas para responder. El proyecto demo "WorkSphere App" ya tiene
tareas con fechas para visualizar en el Gantt.

## 📧 Emails (modo demo)

Por defecto los correos no se envían a internet, solo se imprimen en
la consola donde corre `python app.py`. Para activarlos de verdad,
define las variables de entorno `MAIL_USERNAME` y `MAIL_PASSWORD` con
una cuenta de Gmail y contraseña de aplicación.

## 📦 Módulos totales del sistema

1. Autenticación y Roles (user / admin / superadmin)
2. Dashboard con estadísticas
3. Tareas, Proyectos y Equipos (CRUD completo)
4. Reuniones con acta automática + Email
5. Documentos con control de versiones
6. Evaluaciones 360° + Email
7. LMS — Cursos, Lecciones y Quiz + Email
8. Encuestas + Email
9. Diagrama de Gantt por proyecto
10. Búsqueda Global (SuperAdmin)
11. Auditoría del sistema (SuperAdmin)

## 🗄️ Modelo de datos (18 tablas)

User, Team, TeamMember, Project, Task, Meeting, MeetingMinutes,
Document, DocumentVersion, EvaluationCycle, EvaluationResponse,
Course, Lesson, Enrollment, Survey, SurveyQuestion, SurveyResponse,
AuditLog.

Supera el mínimo de 8 tablas exigido para proyectos de complejidad
media, con relaciones 1:N y N:N correctamente normalizadas mediante
claves foráneas (ej. `TeamMember` como tabla intermedia entre `User`
y `Team`).

## 🛠️ Tecnologías

- Flask 3.x + Flask-SQLAlchemy + Flask-Login
- SQLite (relacional)
- smtplib (envío de correos HTML)
- Jinja2 (motor de plantillas)
- Bootstrap 5 + Font Awesome + Chart.js (diagrama de Gantt y gráficos)

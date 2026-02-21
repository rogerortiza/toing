# Toing

> Get Toing.
> Automatiza tus citas por WhatsApp.

---

## 🟣 ¿Qué es Toing?

**Toing** es una plataforma que automatiza la gestión de citas para pequeños negocios que operan principalmente a través de WhatsApp.

Permite que los clientes:

- Agenden citas
- Reprogramen
- Cancelen
- Reciban confirmaciones automáticas

Todo sin intervención manual del negocio.

---

## 🧩 Problema que resuelve

Muchos pequeños negocios (barberías, estéticas, uñas, psicólogos, consultorios, etc.) gestionan sus citas manualmente usando:

- WhatsApp
- Excel
- Google Calendar

Esto genera:

- Doble agendado
- Horarios ocupados por error
- Pérdida de tiempo respondiendo mensajes repetitivos
- Falta de control centralizado

Toing elimina ese caos.

---

## 🚀 ¿Cómo funciona?

1. El cliente envía un mensaje por WhatsApp.
2. Toing responde automáticamente con un enlace seguro.
3. El cliente selecciona servicio y horario disponible.
4. Se crea la cita.
5. Se envía confirmación automática por WhatsApp.
6. El negocio puede ver y administrar todo desde un panel central.

---

## ⚙️ Stack Tecnológico

- Backend: Django
- API: Django REST Framework
- Base de datos: PostgreSQL
- Infraestructura: Docker + Docker Compose
- Integración: Twilio (WhatsApp API)

---

## 🛠️ Setup local

### 1. Clonar repositorio

```bash
git clone https://github.com/tuusuario/toing.git
cd toing
```

### 2. Configurar variables de entorno

Crear un archivo `.env` en la raíz del proyecto:

```env
DJANGO_SECRET_KEY=
DJANGO_DEBUG=
DJANGO_ALLOWED_HOSTS=
DJANGO_TIME_ZONE=

DATABASE_URL=

TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_WHATSAPP_FROM_E164=
ENABLE_WHATSAPP_OUTBOUND=
```

### 3. Levantar entorno con Docker

```bash
docker compose up --build
```

### 4. Crear superusuario

```bash
docker compose exec web python manage.py createsuperuser
```

Accede a:

- App: http://localhost:8000
- Admin: http://localhost:8000/admin

---

## 🗺️ Roadmap

### Fase 1
- [x] Booking vía link desde WhatsApp
- [x] Generación de slots dinámicos
- [x] Creación de citas
- [x] Confirmación automática por WhatsApp
- [x] Persistencia de mensajes inbound/outbound
- [x] Tracking de delivery status

### Fase 2
- [ ] Cancelación automática vía WhatsApp
- [ ] Reprogramación desde chat
- [ ] Recordatorios automáticos
- [ ] Multi-staff scheduling

### Fase 3
- [ ] Agendado por lenguaje natural
- [ ] Asistente inteligente con IA
- [ ] Dashboard analítico

---

## 🎯 Visión

Toing no es solo una agenda.

Es el asistente que convierte mensajes en citas confirmadas.

---

## 📄 Licencia

MIT

---

## 🌐 Dominio

https://gettoing.com

// Aviso periódico de que la web sigue abierta: si deja de llegar, el trabajador
// suelta el modelo de IA y libera memoria. Corre en un Worker porque el navegador
// frena los temporizadores de las pestañas en segundo plano.
const ping = () => fetch("/api/v1/health/web").catch(() => undefined);
ping();
setInterval(ping, 5000);

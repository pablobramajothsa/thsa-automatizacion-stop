-- Login del visor (como CyTT): usuario sin distinguir mayúsculas y contraseña cifrada con
-- el mismo algoritmo y clave que usaba el sistema anterior (ver stop_web/cifrado.py).
SELECT
	u.id,
	u.username,
	u.`name` AS nombre
FROM
	logistica.users u
WHERE
	UPPER( u.username ) = :username
	AND
	u.password = :password
LIMIT 1;

UPDATE
	logistica.users
SET
	password = :nueva
WHERE
	id = :id
	AND
	password = :actual;

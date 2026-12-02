-- El id generado se lee con cursor.lastrowid (antes: SELECT LAST_INSERT_ID()).
INSERT INTO
	logistica.stopRequest ( method, resource, `key`, token, fromDate, toDate )
VALUES
	( :method, :resource, :key, :token, :fromDate, :toDate );

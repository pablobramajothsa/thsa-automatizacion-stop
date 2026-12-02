SELECT
	s.ctg,
	'STOP' AS tbl
FROM
	logistica.stop s
WHERE
	s.ctg NOT IN ( SELECT c.ctg FROM logistica.cpe c )
	AND
	LENGTH( s.ctg ) >= 11

UNION ALL

SELECT
	w.ctg,
	'williams' AS tbl
FROM
	logistica.williamsDischarge_v9 w
WHERE
	w.CTG NOT IN ( SELECT c.ctg FROM logistica.cpe c )
	AND
	LENGTH( w.CTG ) >= 11
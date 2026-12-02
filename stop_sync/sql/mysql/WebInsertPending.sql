-- INSERT IGNORE como StopClient: un turno que ya estaba pendiente no se pisa.
INSERT IGNORE INTO
	logistica.stopPending ( id, `user`, `date`, species, addresee, runnerV, commercialRepresentative, commercialSender )
VALUES
	( :id, :user, :date, :species, :addresee, :runnerV, :commercialRepresentative, :commercialSender );

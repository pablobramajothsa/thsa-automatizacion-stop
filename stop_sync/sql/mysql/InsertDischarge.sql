INSERT INTO logistica.discharge
	( `point`, `number`, `type`, turn, species, season, transporter, transport, domain, trailerDomain, plant, `client`, origin, destination, distance, tare, grossWeight, netWeight, `field`, receiver, runner, deliverer, contract, ctg )
VALUES	
	( :point, :number, :type, :turn, :species, :season, :transporter, :transport, :domain, :trailerDomain, :plant, :client, :origin, :destination, :distance, :tare, :grossWeight, :netWeight, :field, :receiver, :runner, :deliverer, :contract, :ctg )
ON DUPLICATE KEY UPDATE
	`point` = :point,
	`number` = :number,
	`type` = :type,
	turn = :turn,
	species = :species,
	season = :season,
	transporter = :transporter,
	transport = :transport,
	`domain` = :domain,
	trailerDomain = :trailerDomain,
	plant = :plant,
	`client` = :client,
	origin = :origin,
	destination = :destination,
	distance = :distance,
	tare = :tare,
	grossWeight = :grossWeight,
	netWeight = :netWeight,
	`field` = :field,
	receiver = :receiver,
	runner = :runner,
	deliverer = :deliverer,
	contract = :contract,
	ctg = :ctg;
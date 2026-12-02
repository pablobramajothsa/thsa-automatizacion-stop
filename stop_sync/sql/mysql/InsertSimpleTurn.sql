INSERT INTO
	logistica.ownStatus ( id, name )
VALUES
	( :ownStatus, :ownStatusName )
ON DUPLICATE KEY UPDATE
	name = :ownStatusName;

INSERT INTO
	logistica.stopSimple ( id, currentDate, turn, turnDetail, species, terminal, county, ctg, cp, status, ownStatus, activated, arrived, unloaded, season, renspa, originCode, contract, rucaPlant, netWeight, distance, hours, domain, updated, creationDate )
VALUES
	( :id, :currentDate, :turn, :turnDetail, :species, :terminal, :county, :ctg, :cp, :status, :ownStatus, :activated, :arrived, :unloaded, :season, :renspa, :originCode, :contract, :rucaPlant, :netWeight, :distance, :hours, :domain, :updated, NOW() )
ON DUPLICATE KEY UPDATE
	currentDate = :currentDate,
	turn = :turn,
	turnDetail = :turnDetail,
	species = :species,
	terminal = :terminal,
	county = :county,
	ctg = :ctg,
	cp = :cp,
	status = :status,
	ownStatus = :ownStatus,
	activated = :activated,
	arrived = :arrived,
	unloaded = :unloaded,
	season = :season,
	renspa = :renspa,
	originCode = :originCode,
	contract = :contract,
	rucaPlant = :rucaPlant,
	netWeight = :netWeight,
	distance = :distance,
	hours = :hours,
	domain = :domain;
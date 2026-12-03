// usuários da carga (escrita) e do painel (leitura) no banco dw_acidentes_prf
const bd = db.getSiblingDB("dw_acidentes_prf");
bd.createUser({user: process.env.MONGO_WRITER_USER, pwd: process.env.MONGO_WRITER_PASSWORD,
               roles: [{role: "readWrite", db: "dw_acidentes_prf"}]});
bd.createUser({user: process.env.MONGO_READER_USER, pwd: process.env.MONGO_READER_PASSWORD,
               roles: [{role: "read", db: "dw_acidentes_prf"}]});

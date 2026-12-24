#!/bin/bash
set -euo pipefail
umask 077
cd /var/lib/hello-a14
k(){ k3s kubectl -n hello-ai-a "$@"; }
pg(){ k exec -i deploy/postgres -- "$@"; }
sql(){ pg psql -X -At -v ON_ERROR_STOP=1 -U hello_ai -d "$1" -c "$2"; }
mg(){ k exec -i deploy/mongo -- mongosh --quiet --norc --eval '(()=>{if(!db.getSiblingDB("admin").auth(process.env.MONGO_INITDB_ROOT_USERNAME,process.env.MONGO_INITDB_ROOT_PASSWORD))throw Error("auth"); '"$1"';})()'; }
id=restore_$(date +%s)_$RANDOM
mkdir "$id"
cd "$id"
pg pg_dump -U hello_ai -Fc hello_ai >postgres.dump
# Logical collection export, including BSON types. Synthetic lab only.
mg 'const d=db.getSiblingDB("hello_ai");for(const n of d.getCollectionNames().sort()){const c=d.getCollection(n);print(EJSON.stringify({name:n,docs:c.find().sort({_id:1}).toArray(),indexes:c.getIndexes()}, {relaxed:false}))}' >mongo.jsonl
test -s mongo.jsonl
python3 -c 'import json;assert sum(len(json.loads(line)["docs"]) for line in open("mongo.jsonl"))>0'
pg createdb -U hello_ai "$id"
trap 'pg dropdb -U hello_ai "$id" || echo "Check temporary Postgres DB $id"' EXIT
pg pg_restore -U hello_ai --exit-on-error -d "$id" <postgres.dump
for t in documents document_chunks; do
 q="select count(*),md5(string_agg(row_to_json(x)::text,',' order by id)) from $t x"
 before=$(sql hello_ai "$q")
 after=$(sql "$id" "$q")
 test "$before" = "$after" && test "${after%%|*}" -gt 0 || exit 1
 echo "$t verified ${after%%|*}"
done
k exec -i deploy/mongo -- sh -c 'umask 077; set -C; cat > "$1"' sh "/tmp/$id.jsonl" <mongo.jsonl
trap 'k exec deploy/mongo -- rm -f "/tmp/$id.jsonl"; pg dropdb -U hello_ai "$id"' EXIT
mg "const d=db.getSiblingDB('$id');const file='/tmp/$id.jsonl';"'
if(d.getCollectionNames().length)throw Error("temporary database exists");
try{
const lines=require("fs").readFileSync(file,"utf8").trim().split("\n");
for(const line of lines){
const x=EJSON.parse(line,{relaxed:false}); d.createCollection(x.name);
const c=d.getCollection(x.name);if(x.docs.length)c.insertMany(x.docs);
for(const idx of x.indexes){if(idx.name=="_id_")continue;const {key,v,ns,...opts}=idx;c.createIndex(Object.fromEntries(Object.entries(key).map(([k,t])=>[k,typeof t==="string"?t:Number(t)])),opts)}
if(EJSON.stringify(c.find().sort({_id:1}).toArray(),{relaxed:false})!==EJSON.stringify(x.docs,{relaxed:false}))throw Error("Mongo mismatch")
}
print("MongoDB document comparison passed");
}finally{d.dropDatabase()}'
echo "$id" >verified.txt
tar czf ../last.tgz postgres.dump mongo.jsonl verified.txt
mv ../last.tgz ../verified.tgz
cd ..
sha256sum verified.tgz
echo 'Restore drill passed. Export verified.tgz before teardown.'

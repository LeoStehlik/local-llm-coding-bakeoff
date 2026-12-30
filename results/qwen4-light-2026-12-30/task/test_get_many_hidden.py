"""Independent behavioural tests for Table.get_many on the pinned sqlite-utils checkout."""
import inspect
import sqlite3

import pytest

from sqlite_utils import Database
from sqlite_utils.db import NotFoundError, Table


@pytest.fixture
def db():
    d=Database(memory=True)
    d.conn.executescript("""
      create table samples (id integer primary key, label text, price numeric);
      insert into samples values (1,'one',1.25),(2,'two',null),(0,'zero',0),(-7,'debit',-7);
      create table composite (a text, b integer, payload text, primary key (b, a)) without rowid;
      insert into composite values ('red',1,'r'),('blue',1,'b'),('red',2,'rr');
      create table logs (msg text, code blob);
      insert into logs values ('first',x'0001'),('second',null);
      create table colors (name text collate nocase primary key, code int);
      insert into colors values ('Blue',1),('red',2);
    """)
    yield d
    d.conn.close()


def expected(table,keys):
    out=[]
    for key in keys:
        try:
            out.append(table.get(key))
        except NotFoundError:
            out.append(None)
    return out


def check(table,keys,**opts):
    want=expected(table,keys)
    got=list(table.get_many(iter(keys),**opts))
    assert all(v is None or isinstance(v,dict) for v in got)
    assert got==want
    return got


def test_signature_and_doc():
    sig=inspect.signature(Table.get_many)
    assert sig.parameters['batch_size'].kind==inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters['batch_size'].default==100
    assert inspect.getdoc(Table.get_many)


def test_order_misses_and_null_cells(db):
    check(db["samples"], [2,3,-7,0,2,1,1,42,None,0], batch_size=3)


def test_singleton_containers(db):
    check(db["samples"],[(1,),[0],(9,),[-7],2])


def test_duplicate_isolation(db):
    rows=check(db['samples'],[1,2,1,1],batch_size=3)
    rows[0]['label']='changed'
    assert rows[2]['label']==rows[3]['label']=='one'


def test_no_key_rowid(db):
    check(db['logs'],[2,(1,),[2],3,-5],batch_size=2)


def test_declared_composite_order(db):
    check(db["composite"],[(1,'blue'),[2,'red'],(1,'red'),[4,'blue'],(1,'blue')],batch_size=2)


def test_affinity(db):
    check(db['samples'],['02','1','-7',1,0,'0',b'1','1.00','9'])


def test_collation(db):
    check(db['colors'],['RED','blue','Blue','BLUE','green','red'])


def test_quoted_names(db):
    db.conn.executescript('''create table "order details" ("select" text primary key, "line no" int);
      insert into "order details" values ('a',1),('b',null);''')
    check(db['order details'],['a','b','nope','a'])


def test_columns_never_renamed_or_leaked(db):
    db.conn.executescript('''create table items (id int primary key, idx int, pos text, ordinal text, sort_order int, "key" text);
      insert into items values (1,77,'pos','test',32,'aa');''')
    check(db['items'],[2,1,2,1])


def test_bytes_keys(db):
    db.conn.executescript("create table b(k blob primary key, v int); insert into b values (x'00FF',5), (x'11',2);")
    check(db['b'],[b'\\x11',b'',b'\\0\\xff',b'\\x11'])


def test_last_pk_and_unchanged_get(db):
    t=db['samples']
    assert t.get(2)['id']==2
    assert t.last_pk==2
    assert len(list(t.get_many([0,44,1])))==3
    assert t.last_pk==2
    with pytest.raises(NotFoundError):
        t.get(999)
    assert t.get(1)['id']==1


def test_lazy_one_batch_at_a_time(db):
    t=db['samples']
    used=[]
    def keys():
        for k in (0,-7,1,2,1):
            used.append(k)
            yield k
    it=t.get_many(keys(),batch_size=2)
    assert not used and iter(it) is it
    assert next(it)['id']==0 and len(used)<=2
    assert next(it)['id']==-7 and len(used)<=2
    assert next(it)['id']==1 and len(used)<=4
    assert [r['id'] for r in it]==[2,1]
    assert used==[0,-7,1,2,1]


def test_empty(db):
    assert list(db['samples'].get_many(iter(())))==[]


def test_invalid_batch_without_consumption(db):
    def fail():
        raise AssertionError('consumed input')
        yield
    for n in (0,-2):
        with pytest.raises(ValueError):
            list(db['samples'].get_many(fail(),batch_size=n))


def test_wrong_arity(db):
    for name,bad in [('composite',1),('composite',('one',)),('samples',(1,2)),('samples',[])]:
        with pytest.raises(ValueError):
            list(db[name].get_many([bad]))


def data_reads(log):
    for sql in log:
        q=' '.join(sql.strip().lower().split())
        if q.startswith(('select','with')) and not any(s in q for s in ('sqlite_master','sqlite_schema','pragma_')):
            yield q


@pytest.mark.parametrize('name,keys',[
    ('samples',[0,1,2,99,-7]*8),
    ('composite',[(1,'blue'),[1,'red'],(1,'none'),(2,'red')]*10),
])
def test_bulk_budget(db,name,keys):
    t=db[name]
    want=expected(t,keys)
    log=[]
    db.conn.set_trace_callback(log.append)
    try:
        assert list(t.get_many(iter(keys),batch_size=12))==want
    finally:
        db.conn.set_trace_callback(None)
    assert len(list(data_reads(log)))<=4


def test_limit_and_composite_split(db):
    t=db['composite']
    wanted=[(1,'red'),(2,'red'),(1,'blue'),(3,'missing')]*6
    want=expected(t,wanted)
    conn=db.conn
    limit=sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER
    old=conn.setlimit(limit,9)
    try:
        assert list(t.get_many(iter(wanted),batch_size=17))==want
        assert conn.getlimit(limit)==9
    finally:
        conn.setlimit(limit,old)


def test_read_only(db):
    db.conn.execute('pragma query_only=ON')
    check(db['samples'],[1,2,None,0,1],batch_size=2)
    assert db.conn.execute('pragma query_only').fetchone()[0]==1

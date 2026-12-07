"""Transparent witness checker for the private-budget machine derivation.

THIS IS NOT A ZERO-KNOWLEDGE PROOF. Records expose the program, addresses,
registers and paths to the local checker; never publish them as a private proof.
BLAKE2b stands in for the specified hash circuit. The purpose is to execute
the relation, validate its induction, and test attacks before arithmetization.
"""
from dataclasses import dataclass
import hashlib
import json
import secrets
import struct

P=2**64-2**32+1
OPS=('CONST','ADD','MUL','LOAD','STORE','RESCALE','HALT','NOP')
ZERO_SALT=bytes(32)


def H(*parts):
    return hashlib.blake2b(b''.join(parts),digest_size=32).digest()


def signed(x):
    return x if x <= P//2 else x-P


def word_leaf(value,salt):
    if type(value) is not int or not 0<=value<P or len(salt)!=32:
        raise ValueError('noncanonical word')
    return H(b'word',value.to_bytes(8,'little'),salt)


@dataclass(frozen=True)
class Instruction:
    op: str
    dst: int=0
    a: int=0
    b: int=0
    imm: int=0

    def encode(self):
        if self.op not in OPS or any(type(i) is not int or not 0<=i<8 for i in (self.dst,self.a,self.b)):
            raise ValueError('invalid instruction')
        if type(self.imm) is not int or not 0<=self.imm<P:
            raise ValueError('noncanonical immediate')
        return struct.pack('<BBBBQ',OPS.index(self.op),self.dst,self.a,self.b,self.imm)


def code_leaf(ins,salt):
    if len(salt)!=32: raise ValueError('invalid program salt')
    return H(b'code',ins.encode(),salt)


def path_root(leaf,index,path):
    if type(index) is not int or not 0<=index<1<<len(path):
        raise ValueError('Merkle index out of range')
    if len(leaf)!=32 or any(len(s)!=32 for s in path):
        raise ValueError('digest size')
    for sibling in path:
        leaf=H(b'node',sibling,leaf) if index&1 else H(b'node',leaf,sibling)
        index>>=1
    return leaf


class Tree:
    def __init__(self,leaves):
        if not leaves or len(leaves)&(len(leaves)-1): raise ValueError('power-of-two tree required')
        self.levels=[list(leaves)]
        while len(self.levels[-1])>1:
            row=self.levels[-1]
            self.levels.append([H(b'node',row[j],row[j+1]) for j in range(0,len(row),2)])

    @property
    def root(self): return self.levels[-1][0]

    def path(self,index):
        out=[]
        for row in self.levels[:-1]:
            out.append(row[index^1]);index//=2
        return out

    def update(self,index,leaf):
        self.levels[0][index]=leaf
        for level in range(1,len(self.levels)):
            index//=2;lower=self.levels[level-1]
            self.levels[level][index]=H(b'node',lower[2*index],lower[2*index+1])


def capacity(budget):
    if type(budget) is not int or budget<1: raise ValueError('positive budget required')
    return 1<<(budget-1).bit_length()


def compile_dense(layers,width,n):
    """Toy typed DAG: x <- seed repeated D times; L dense layers, rescale each;
    output sum(x). Program length = L*D*(6*D+4)+5*D+6, including HALT.
    """
    if min(layers,width)<1 or layers*width*width>n or (layers+1)*width>n:
        raise ValueError('model storage/workspace capacity exceeded')
    p=[]
    def emit(op,dst=0,a=0,b=0,imm=0): p.append(Instruction(op,dst,a,b,imm))
    emit('CONST',0,imm=n);emit('LOAD',1,a=0)
    for j in range(width):
        emit('CONST',0,imm=2*n+j);emit('STORE',a=0,b=1)
    for layer in range(layers):
        for i in range(width):
            emit('CONST',3,imm=0)
            for k in range(width):
                emit('CONST',0,imm=2*n+layer*width+k);emit('LOAD',1,a=0)
                emit('CONST',0,imm=(layer*width+i)*width+k);emit('LOAD',2,a=0)
                emit('MUL',4,a=1,b=2);emit('ADD',3,a=3,b=4)
            emit('RESCALE',5,a=3)
            emit('CONST',0,imm=2*n+(layer+1)*width+i);emit('STORE',a=0,b=5)
    emit('CONST',3,imm=0)
    for j in range(width):
        emit('CONST',0,imm=2*n+layers*width+j);emit('LOAD',1,a=0);emit('ADD',3,a=3,b=1)
    emit('CONST',0,imm=3*n);emit('STORE',a=0,b=3);emit('HALT')
    return p


def make_model(layers,width,budget,weights=None):
    n=capacity(budget);program=compile_dense(layers,width,n)
    if len(program)>budget: raise ValueError('execution budget exceeded')
    if weights is None: weights=[((j*7+3)%9)-4 for j in range(layers*width*width)]
    if len(weights)!=layers*width*width or any(abs(w)>8 for w in weights):
        raise ValueError('toy weight policy')
    seed=secrets.token_bytes(32)
    salts=lambda label,count:[H(seed,label,j.to_bytes(8,'little')) for j in range(count)]
    psalts=salts(b'program',n);wsalts=salts(b'weights',n)
    code=program+[Instruction('NOP')]*(n-len(program))
    words=[w%P for w in weights]+[0]*(n-len(weights))
    pt=Tree([code_leaf(x,s) for x,s in zip(code,psalts)])
    wt=Tree([word_leaf(x,s) for x,s in zip(words,wsalts)])
    metadata=json.dumps([layers,width,len(weights)],separators=(',',':')).encode()
    return {'architecture':(layers,width),'weights':list(weights),'program':code,
            'psalts':psalts,'words':words,'wsalts':wsalts,'pt':pt,'wt':wt,
            'metadata_salt':seed,'gamma':(H(b'meta',metadata,seed),pt.root,wt.root),
            'budget':budget,'real_steps':len(program)}


def check_onboarding(model):
    try:
        L,D=model['architecture'];n=capacity(model['budget'])
        expected=compile_dense(L,D,n)
        if len(expected)>model['budget'] or model['program']!=expected+[Instruction('NOP')]*(n-len(expected)):
            return False
        if len(model['weights'])!=L*D*D or any(abs(w)>8 for w in model['weights']): return False
        words=[w%P for w in model['weights']]+[0]*(n-L*D*D)
        if model['words']!=words:return False
        if len(model['psalts'])!=n or len(model['wsalts'])!=n or len(model['metadata_salt'])!=32:
            return False
        rp=Tree([code_leaf(x,s) for x,s in zip(model['program'],model['psalts'])]).root
        rm=Tree([word_leaf(x,s) for x,s in zip(words,model['wsalts'])]).root
        meta=json.dumps([L,D,len(model['weights'])],separators=(',',':')).encode()
        return model['gamma']==(H(b'meta',meta,model['metadata_salt']),rp,rm)
    except (ValueError,KeyError,TypeError,IndexError): return False


def input_bank(value,n):
    words=[value%P]+[0]*(n-1)
    # Public deterministic input here is ONLY a transparent test fixture.
    # Private deployments need the input-binding/hiding relation in the text.
    return words,[ZERO_SALT]*n,Tree([word_leaf(v,ZERO_SALT) for v in words])


def initial_root(rm,ri,n):
    z=word_leaf(0,ZERO_SALT)
    for _ in range(n.bit_length()-1): z=H(b'node',z,z)
    return H(b'node',H(b'node',rm,ri),H(b'node',z,z))


def transition(ins,regs,halted,old_value,n,shift):
    ins.encode()
    if (halted and ins.op!='NOP') or (not halted and ins.op=='NOP'):
        raise ValueError('invalid termination/padding')
    address=regs[ins.a] if ins.op in ('LOAD','STORE') else 0
    if not 0<=address<4*n: raise ValueError('address range')
    if ins.op=='STORE' and address<2*n: raise ValueError('read-only bank store')
    new=list(regs);op=ins.op
    if op=='CONST':new[ins.dst]=ins.imm
    elif op=='ADD':new[ins.dst]=(regs[ins.a]+regs[ins.b])%P
    elif op=='MUL':new[ins.dst]=regs[ins.a]*regs[ins.b]%P
    elif op=='LOAD':new[ins.dst]=old_value
    elif op=='RESCALE':new[ins.dst]=(signed(regs[ins.a])//(1<<shift))%P
    return address,new,halted or op=='HALT',op=='STORE'


def make_trace(model,input_value=16,shift=3):
    n=capacity(model['budget']);iw,isalts,it=input_bank(input_value,n)
    words=model['words']+iw+[0]*(2*n)
    salts=model['wsalts']+isalts+[ZERO_SALT]*(2*n)
    tree=Tree([word_leaf(v,s) for v,s in zip(words,salts)])
    if tree.root!=initial_root(model['gamma'][2],it.root,n): raise AssertionError('initial-root composition')
    regs=[0]*8;halt=False;events=[]
    for t in range(model['budget']):
        ins=model['program'][t];addr=regs[ins.a] if ins.op in ('LOAD','STORE') else 0
        if not 0<=addr<4*n: raise ValueError('address range')
        path=tree.path(addr);old=words[addr];old_salt=salts[addr]
        address,next_regs,next_halt,write=transition(ins,regs,halt,old,n,shift)
        salt_new=secrets.token_bytes(32)
        event={'instruction':ins,'code_salt':model['psalts'][t], 'code_path':model['pt'].path(t),
               'old_value':old,'old_salt':old_salt,'memory_path':path,'new_salt':salt_new,
               'regs_before':list(regs),'halt_before':halt,'root_before':tree.root}
        if write:
            words[addr]=regs[ins.b];salts[addr]=salt_new
            tree.update(addr,word_leaf(words[addr],salt_new))
        regs,halt=next_regs,next_halt
        event.update(regs_after=list(regs),halt_after=halt,root_after=tree.root);events.append(event)
    out=3*n
    return {'events':events,'input_root':it.root,'output':words[out],
            'output_salt':salts[out],'output_path':tree.path(out)}


def check_execution(gamma,budget,input_root,expected_output,trace,shift=3):
    try:
        n=capacity(budget);hp=n.bit_length()-1;hm=hp+2
        if len(gamma)!=3 or any(len(x)!=32 for x in gamma):return False
        if trace['input_root']!=input_root or len(trace['events'])!=budget:return False
        regs=[0]*8;halt=False;root=initial_root(gamma[2],input_root,n)
        for t,e in enumerate(trace['events']):
            ins=e['instruction']
            if len(e['code_path'])!=hp or len(e['memory_path'])!=hm:return False
            if path_root(code_leaf(ins,e['code_salt']),t,e['code_path'])!=gamma[1]:return False
            if e['regs_before']!=regs or e['halt_before']!=halt or e['root_before']!=root:return False
            address,new,nh,write=transition(ins,regs,halt,e['old_value'],n,shift)
            if path_root(word_leaf(e['old_value'],e['old_salt']),address,e['memory_path'])!=root:return False
            proposed=path_root(word_leaf(regs[ins.b],e['new_salt']),address,e['memory_path'])
            next_root=proposed if write else root
            if e['regs_after']!=new or e['halt_after']!=nh or e['root_after']!=next_root:return False
            regs,halt,root=new,nh,next_root
        if not halt or len(trace['output_path'])!=hm or trace['output']!=expected_output%P:return False
        return path_root(word_leaf(trace['output'],trace['output_salt']),3*n,trace['output_path'])==root
    except (ValueError,KeyError,TypeError,IndexError,AttributeError):return False


def direct_dense(model,input_value=16,shift=3):
    L,D=model['architecture'];x=[input_value]*D
    for layer in range(L):
        x=[sum(x[k]*model['weights'][(layer*D+i)*D+k] for k in range(D))//(1<<shift)
           for i in range(D)]
    return sum(x)%P


def public_layout(budget):
    n=capacity(budget);h=n.bit_length()-1
    return {'steps':budget,'registers':8,'model_roots':3,'program_path':h,
            'memory_path':h+2,'memory_words':4*n,'hash_node_calls_per_step':3*h+4}

"""Executable linear/quadratic BLAKE3 gadget, for CPU engineering estimates.

Implements single-chunk (<=1024 byte) unkeyed 32-byte digests. The round
schedule follows VerInf/prover/kernels/blake3_compress.cuh. No GPU is used.
Bits are field witnesses: XOR is one quadratic equation; a 32-bit addition
has 32 Boolean output bits, one Boolean carry and one packed linear equation.
Rotations/permutations are wiring. This deliberately unoptimized circuit does
not constant-fold gates or use lookup tables. Its count is NOT a lower bound
on other hash arithmetizations, nor a measured proving time.
"""
from collections import Counter

P=2**64-2**32+1
IV=(0x6A09E667,0xBB67AE85,0x3C6EF372,0xA54FF53A,
    0x510E527F,0x9B05688C,0x1F83D9AB,0x5BE0CD19)
PERM=(2,6,3,10,7,0,4,13,1,11,12,5,9,14,15,8)


class Circuit:
    def __init__(self):
        self.values=[0,1]
        self.booleans=[];self.xors=[];self.additions=[]
        self.counts=Counter()

    def wire(self,value):
        self.values.append(value);return len(self.values)-1

    def boolean(self,value,kind):
        i=self.wire(value);self.booleans.append(i);self.counts[kind]+=1
        return i

    def constant(self,value):return tuple((value>>j)&1 for j in range(32))

    def input_bytes(self,data):
        # Padding bytes are public zeros, not additional unconstrained input.
        bits=[self.boolean((b>>j)&1,'input_boolean') for b in data for j in range(8)]
        bits.extend([0]*(512-len(bits)))
        return [tuple(bits[32*j:32*(j+1)]) for j in range(16)]

    def integer(self,word):return sum(self.values[i]<<j for j,i in enumerate(word))

    def xor(self,a,b):
        out=tuple(self.wire(self.values[x]^self.values[y]) for x,y in zip(a,b))
        self.xors.extend(zip(a,b,out));self.counts['xor_quadratic']+=32
        return out

    def add(self,a,b):
        v=self.integer(a)+self.integer(b)
        out=tuple(self.boolean((v>>j)&1,'addition_boolean') for j in range(32))
        carry=self.boolean(v>>32,'addition_boolean')
        self.additions.append((a,b,out,carry));self.counts['addition_linear']+=1
        return out

    def rotate(self,a,n):return a[n:]+a[:n]

    def check(self):
        if self.values[:2]!=[0,1]:return False
        if any((self.values[i]*(self.values[i]-1))%P for i in self.booleans):return False
        if any((self.values[z]-self.values[x]-self.values[y]+2*self.values[x]*self.values[y])%P
               for x,y,z in self.xors):return False
        return all((self.integer(a)+self.integer(b)-self.integer(out)-(1<<32)*self.values[c])%P==0
                   for a,b,out,c in self.additions)

    def compress(self,cv,message,block_len,flags):
        s=list(cv)+[self.constant(x) for x in IV[:4]]+[
            self.constant(0),self.constant(0),self.constant(block_len),self.constant(flags)]
        m=list(message)
        def g(a,b,c,d,x,y):
            s[a]=self.add(self.add(s[a],s[b]),x)
            s[d]=self.rotate(self.xor(s[d],s[a]),16)
            s[c]=self.add(s[c],s[d]);s[b]=self.rotate(self.xor(s[b],s[c]),12)
            s[a]=self.add(self.add(s[a],s[b]),y)
            s[d]=self.rotate(self.xor(s[d],s[a]),8)
            s[c]=self.add(s[c],s[d]);s[b]=self.rotate(self.xor(s[b],s[c]),7)
        for _ in range(7):
            for a,b,c,d,i in ((0,4,8,12,0),(1,5,9,13,2),(2,6,10,14,4),(3,7,11,15,6),
                               (0,5,10,15,8),(1,6,11,12,10),(2,7,8,13,12),(3,4,9,14,14)):
                g(a,b,c,d,m[i],m[i+1])
            m=[m[j] for j in PERM]
        self.counts['compressions']+=1
        return [self.xor(s[j],s[j+8]) for j in range(8)]

    def digest(self,data):
        if len(data)>1024:raise ValueError('single-chunk gadget only')
        cv=[self.constant(x) for x in IV]
        blocks=[data[j:j+64] for j in range(0,len(data),64)] or [b'']
        for j,block in enumerate(blocks):
            flags=(1 if j==0 else 0)|(2|8 if j==len(blocks)-1 else 0)
            cv=self.compress(cv,self.input_bytes(block),len(block),flags)
        return b''.join(self.integer(w).to_bytes(4,'little') for w in cv)

    def statistics(self):
        c=self.counts
        return {**dict(c),'constraints':len(self.booleans)+len(self.xors)+len(self.additions),
                'core_constraints':c['addition_boolean']+c['xor_quadratic']+c['addition_linear'],
                'witness_wires':len(self.values)-2,
                'assumption':'unoptimized BLAKE3 bit gadget; excludes path muxes, pins and interpreter'}


def hash_cost(byte_length):
    c=Circuit();c.digest(bytes(byte_length));return c.statistics()

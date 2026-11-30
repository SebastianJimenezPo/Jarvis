"""ElevenLabs key, independent of Groq. Never read or write a key file."""
import os
from jarvis.next.credentials import _windows_api
TARGET='JarvisNext/ElevenLabs'


def read_key():
    value=os.environ.get('ELEVENLABS_API_KEY')
    if value:return value
    if os.name!='nt':return None
    try:
        ct,Credential,api=_windows_api();ptr=ct.POINTER(Credential)()
        if not api.CredReadW(TARGET,1,0,ct.byref(ptr)):return None
        try:
            if not 1<=ptr.contents.CredentialBlobSize<=256:return None
            return ct.string_at(ptr.contents.CredentialBlob,ptr.contents.CredentialBlobSize).decode('utf-8')
        finally:api.CredFree(ptr)
    except Exception:return None


def store_key(value):
    if os.name!='nt' or not isinstance(value,str) or not 8<=len(value)<=256 or any(c.isspace() for c in value):
        raise ValueError('Invalid credential')
    ct,Credential,api=_windows_api();raw=value.encode();buf=ct.create_string_buffer(raw)
    item=Credential(Type=1,TargetName=TARGET,UserName='JarvisNext',Persist=2,
        CredentialBlobSize=len(raw),CredentialBlob=ct.cast(buf,ct.POINTER(ct.c_ubyte)))
    try:
        if not api.CredWriteW(ct.byref(item),0):raise RuntimeError('Credential store unavailable')
    finally:ct.memset(buf,0,len(raw))

"""Prueba únicamente la construcción y la lectura de solicitudes. No abre la red."""
import base64
from email.parser import BytesParser
from email.policy import default
import json
from unittest.mock import patch,Mock
from comparar_api import SERVICIOS,MODELOS,consultar,wav

def probar():
    for nombre,(host,_) in SERVICIOS.items():
        pcm=bytes(32000)
        texto="Prueba"
        data={"text":texto}
        if nombre=="deepgram":
            data={"results":{"channels":[{"alternatives":[{"transcript":texto}]}]}}
        if nombre=="cloudflare":
            data={"result":data}
        respuesta=Mock(status=200,read=Mock(return_value=json.dumps(data).encode()))
        with patch('http.client.HTTPSConnection') as api:
            conexion=api.return_value
            conexion.getresponse.return_value=respuesta
            assert consultar(nombre,"secreto","a"*32,pcm)==texto
            assert api.call_args.args[0]==host
            metodo,ruta,cuerpo,headers=conexion.request.call_args.args
            assert metodo=="POST" and "secreto" not in ruta and b"secreto" not in cuerpo
            assert headers["Authorization"].endswith(" secreto")
            if nombre=="deepgram":
                assert "mip_opt_out=true" in ruta and cuerpo==wav(pcm)
            elif nombre=="cloudflare":
                assert base64.b64decode(json.loads(cuerpo)["audio"])==wav(pcm)
            else:
                msg=BytesParser(policy=default).parsebytes(
                    ("Content-Type: "+headers["Content-Type"]+"\r\n\r\n").encode()+cuerpo)
                campos={p.get_param('name',header='content-disposition'):p.get_payload(decode=True)
                        for p in msg.iter_parts()}
                assert campos["file"]==wav(pcm)
                if nombre in MODELOS:
                    assert campos["model"].decode()==MODELOS[nombre]
            conexion.close.assert_called_once()
    print("Formatos de seis rutas comprobados sin red")

if __name__=="__main__":
    probar()

"""Run actual local VSE OCR on a generated image. Does not download a model."""
from pathlib import Path
import os,sys
BASE=Path(__file__).resolve().parent

def main():
    repo=BASE/'vendor'/'vse732'
    if not repo.is_dir():raise RuntimeError('VSE checkout not installed.')
    os.chdir(repo);sys.path.insert(0,str(repo))
    os.environ['QT_QPA_PLATFORM']='offscreen';os.environ['PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK']='True';os.environ['FLAGS_use_mkldnn']='0'
    import cv2,numpy as np,paddle,paddleocr
    from backend.config import config,qconfig
    from backend.tools.hardware_accelerator import HardwareAccelerator
    from backend.tools.ocr import OcrRecogniser
    from ocr_compat737 import configure
    qconfig.set(config.language,'vi',save=False);qconfig.set(config.mode,'fast',save=False)
    accel=HardwareAccelerator.instance();accel.set_enabled(False)
    reader=OcrRecogniser();reader.hardware_accelerator=accel;configure(reader,accel)
    image=np.zeros((160,640,3),np.uint8)
    cv2.putText(image,'HELLO 123',(30,100),cv2.FONT_HERSHEY_SIMPLEX,2,(255,255,255),3,cv2.LINE_AA)
    _,rows=reader.predict(image)
    text=' '.join(str(r[0]) for r in rows)
    print('Paddle',paddle.__version__,'PaddleOCR',paddleocr.__version__,'CPU oneDNN disabled',flush=True)
    print('OCR:',text,flush=True)
    if 'HELLO' not in text.upper().replace(' ','') or '123' not in text:raise RuntimeError('OCR smoke test did not recognize the test text.')
    print('PASS: actual CPU OCR inference. This does not certify every Vietnamese subtitle.')

if __name__=='__main__':main()

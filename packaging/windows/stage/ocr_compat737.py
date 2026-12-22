"""Build local OCR from the pinned VSE model directories, without oneDNN/PIR.
No model download or upstream repository mutation at runtime.
"""
from pathlib import Path
import os


def paddle_options(model_config, cuda=False):
    from cpu738 import enabled, inference_threads
    if enabled():cuda=False
    det=model_config.DET_MODEL_PATH;rec=model_config.REC_MODEL_PATH
    for name,path in [('detector',det),('recognizer',rec)]:
        if not path or not (Path(path)/'inference.pdiparams').is_file():
            raise RuntimeError(f'VSE local {name} weights missing. Install/update VSE before OCR.')
    args=dict(text_detection_model_dir=str(det),text_recognition_model_dir=str(rec),
              use_doc_orientation_classify=False,use_doc_unwarping=False,use_textline_orientation=False,
              text_rec_score_thresh=0,device='gpu:0' if cuda else 'cpu',
              enable_mkldnn=False,cpu_threads=max(1,min(6,(os.cpu_count() or 4)-2)))
    if enabled():args["cpu_threads"]=min(6,inference_threads())
    for key,attr in [('text_detection_model_name','DET_MODEL_NAME'),('text_recognition_model_name','REC_MODEL_NAME')]:
        name=getattr(model_config,attr,None)
        if name:args[key]=name
    return args


def configure(recognizer, accel):
    if not hasattr(recognizer,'init_model'):return recognizer  # test doubles only
    def init():
        from backend.tools.paddle_model_config import PaddleModelConfig
        from paddleocr import PaddleOCR
        return PaddleOCR(**paddle_options(PaddleModelConfig(accel),bool(accel.has_cuda())))
    recognizer.init_model=init
    return recognizer


def is_pir_error(exc):
    s=str(exc).lower()
    return 'convertpirattribute2runtimeattribute' in s or 'onednn_instruction.cc' in s


def explain(exc):
    if is_pir_error(exc):
        return RuntimeError('Paddle CPU PIR/oneDNN inference failed despite compatibility mode. Run KIEM_TRA_OCR_737.bat, inspect installed Paddle/PaddleOCR versions. '+str(exc))
    return exc

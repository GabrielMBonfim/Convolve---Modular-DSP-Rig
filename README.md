# Convolve---Modular-DSP-Rig
Plataforma desktop em Python para processamento de instrumentos em tempo real com baixa latência, cadeia de efeitos reconfigurável, convolução de gabinetes (IR), afinador cromático e análise espectral ao vivo.




# Preparar o ambiente Python (Ambiente Virtual)
python -m venv venv
.\venv\Scripts\Activate
pip install numpy scipy sounddevice     ---- apenas para a etapa 1
pip install neural-amp-modeler
$env:SETUPTOOLS_SCM_PRETEND_VERSION_FOR_NEURAL_AMP_MODELER="0.12.0"; pip install --upgrade https://github.com/sdatkinson/neural-amp-modeler/archive/refs/heads/main.zip
pip install --upgrade https://github.com/sdatkinson/neural-amp-modeler/archive/refs/heads/main.zip

pip freeze > requirements.txt
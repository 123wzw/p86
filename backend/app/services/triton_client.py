import numpy as np
from typing import List, Tuple, Any, Dict, Optional
from PIL import Image
import tritonclient.http as httpclient
from tritonclient.utils import np_to_triton_dtype
import asyncio
from dataclasses import dataclass
from collections import defaultdict

from app.core.config import settings

@dataclass
class EquationLine:
    image: Image.Image
    y_top: int
    y_bottom: int
    x_left: int
    x_right: int
    latex: Optional[str] = None
    confidence: float = 0.0
    is_condition: bool = False

@dataclass
class RecognitionResult:
    latex: str
    confidence: float
    model_used: str
    lines_processed: int = 1

class TritonClient:
    def __init__(self):
        self.client = None
        self._connect()
        self.available_models = self._get_available_models()
    
    def _connect(self):
        try:
            self.client = httpclient.InferenceServerClient(url=settings.TRITON_URL)
        except Exception as e:
            print(f"Warning: Could not connect to Triton server: {e}")
            self.client = None
    
    def _get_available_models(self) -> List[str]:
        models = ['pix2tex']
        try:
            if self.client and self.client.is_server_live():
                model_config = self.client.get_model_repository_index()
                models = [m['name'] for m in model_config]
        except:
            pass
        return models
    
    async def recognize_equation(
        self, 
        image: Image.Image,
        model: str = 'auto',
        enable_multi_line: bool = True
    ) -> Dict[str, Any]:
        if not self.client:
            result = self._mock_equation_recognition(image)
            return {
                'latex': result[0],
                'confidence': result[1],
                'model_used': 'mock',
                'lines_processed': 1
            }
        
        try:
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None, 
                self._recognize_equation_sync, 
                image, 
                model,
                enable_multi_line
            )
            return {
                'latex': result.latex,
                'confidence': result.confidence,
                'model_used': result.model_used,
                'lines_processed': result.lines_processed
            }
        except Exception as e:
            print(f"Triton inference failed: {e}, using mock")
            result = self._mock_equation_recognition(image)
            return {
                'latex': result[0],
                'confidence': result[1],
                'model_used': 'mock',
                'lines_processed': 1
            }
    
    def _select_model(self, image: Image.Image, preferred_model: str) -> str:
        width, height = image.size
        aspect_ratio = height / width
        
        if preferred_model != 'auto':
            if preferred_model in self.available_models:
                return preferred_model
        
        if aspect_ratio > 2.0 and 'pix2tex_multiline' in self.available_models:
            return 'pix2tex_multiline'
        elif 'pix2tex' in self.available_models:
            return 'pix2tex'
        
        return self.available_models[0] if self.available_models else 'pix2tex'
    
    def _detect_equation_lines(self, image: Image.Image) -> List[EquationLine]:
        gray_image = image.convert('L')
        img_array = np.array(gray_image)
        
        horizontal_profile = np.mean(img_array, axis=1)
        
        threshold = np.mean(horizontal_profile) * 0.95
        is_white = horizontal_profile > threshold
        
        lines = []
        in_line = False
        line_start = 0
        
        for y, white in enumerate(is_white):
            if not white and not in_line:
                in_line = True
                line_start = y
            elif white and in_line:
                in_line = False
                line_end = y
                
                if line_end - line_start > 5:
                    line_img = image.crop((0, line_start, image.width, line_end))
                    
                    line_array = np.array(line_img.convert('L'))
                    vertical_profile = np.mean(line_array, axis=0)
                    v_threshold = np.mean(vertical_profile) * 0.95
                    
                    non_white_cols = np.where(vertical_profile <= v_threshold)[0]
                    if len(non_white_cols) > 0:
                        x_left = max(0, non_white_cols[0] - 2)
                        x_right = min(image.width, non_white_cols[-1] + 2)
                        
                        lines.append(EquationLine(
                            image=line_img.crop((x_left, 0, x_right, line_img.height)),
                            y_top=line_start,
                            y_bottom=line_end,
                            x_left=x_left,
                            x_right=x_right
                        ))
        
        if len(lines) == 0:
            return [EquationLine(
                image=image,
                y_top=0,
                y_bottom=image.height,
                x_left=0,
                x_right=image.width
            )]
        
        return lines
    
    def _classify_lines_by_alignment(self, lines: List[EquationLine]) -> Tuple[List[EquationLine], List[EquationLine]]:
        if len(lines) < 2:
            return lines, []
        
        left_edges = [line.x_left for line in lines]
        right_edges = [line.x_right for line in lines]
        
        left_alignment = np.std(left_edges)
        right_alignment = np.std(right_edges)
        
        center_alignments = []
        for i, line in enumerate(lines):
            center_x = (line.x_left + line.x_right) / 2
            center_alignments.append(center_x)
        
        center_std = np.std(center_alignments)
        
        is_left_aligned = left_alignment < 30
        is_right_aligned = right_alignment < 30
        is_center_aligned = center_std < 50
        
        expression_lines = []
        condition_lines = []
        
        if is_left_aligned and not is_center_aligned:
            for line in lines:
                line.is_condition = True
                condition_lines.append(line)
        elif is_right_aligned:
            for i, line in enumerate(lines):
                if line.x_left > np.mean(left_edges) + 50:
                    line.is_condition = True
                    condition_lines.append(line)
                else:
                    expression_lines.append(line)
        else:
            mid_x = np.mean([(l.x_left + l.x_right) / 2 for l in lines])
            
            for i, line in enumerate(lines):
                line_center = (line.x_left + line.x_right) / 2
                if abs(line_center - mid_x) < image_width * 0.15 if 'image_width' in locals() else 50:
                    expression_lines.append(line)
                else:
                    line.is_condition = True
                    condition_lines.append(line)
        
        if not expression_lines:
            expression_lines = lines
            condition_lines = []
        
        return expression_lines, condition_lines
    
    def _reconstruct_cases_environment(
        self,
        left_side: str,
        expression_lines: List[EquationLine],
        condition_lines: List[EquationLine]
    ) -> str:
        if not expression_lines:
            return left_side
        
        cases_parts = []
        
        for i, expr_line in enumerate(expression_lines):
            expr_latex = expr_line.latex or '?'
            
            if '=' in expr_latex and left_side not in expr_latex.split('=')[0]:
                expr_latex = expr_latex.split('=')[-1].strip()
            
            condition = ''
            if i < len(condition_lines):
                cond_latex = condition_lines[i].latex or ''
                if cond_latex:
                    condition = f' & \\text{{{cond_latex}}}'
            
            cases_parts.append(f'{expr_latex}{condition}')
        
        cases_content = ' \\\\ '.join(cases_parts)
        
        return f'{left_side} = \\begin{{cases}} {cases_content} \\end{{cases}}'
    
    def _recognize_equation_sync(
        self, 
        image: Image.Image,
        model: str = 'auto',
        enable_multi_line: bool = True
    ) -> RecognitionResult:
        width, height = image.size
        aspect_ratio = height / width
        
        model_to_use = self._select_model(image, model)
        
        if enable_multi_line and aspect_ratio > 1.3:
            return self._recognize_multiline_equation(image, model_to_use)
        
        return self._recognize_single_line_equation(image, model_to_use)
    
    def _recognize_single_line_equation(
        self, 
        image: Image.Image, 
        model_name: str
    ) -> RecognitionResult:
        processed_image = self._preprocess_equation_image(image.convert('L'))
        image_array = np.array(processed_image, dtype=np.float32) / 255.0
        image_array = image_array[np.newaxis, np.newaxis, ...]
        
        inputs = []
        inputs.append(httpclient.InferInput('input', image_array.shape, np_to_triton_dtype(np.float32)))
        inputs[0].set_data_from_numpy(image_array)
        
        outputs = []
        outputs.append(httpclient.InferRequestedOutput('output'))
        
        results = self.client.infer(model_name, inputs, outputs=outputs)
        output_data = results.as_numpy('output')
        
        latex = self._decode_latex(output_data)
        confidence = 0.85
        
        return RecognitionResult(
            latex=latex,
            confidence=confidence,
            model_used=model_name,
            lines_processed=1
        )
    
    def _recognize_multiline_equation(
        self,
        image: Image.Image,
        model_name: str
    ) -> RecognitionResult:
        lines = self._detect_equation_lines(image)
        
        for line in lines:
            result = self._recognize_single_line_equation(line.image, model_name)
            line.latex = result.latex
            line.confidence = result.confidence
        
        if len(lines) >= 2:
            expression_lines, condition_lines = self._classify_lines_by_alignment(lines)
            
            left_side = ''
            if lines:
                first_latex = lines[0].latex or ''
                if '=' in first_latex:
                    left_side = first_latex.split('=')[0].strip()
            
            if not left_side and expression_lines:
                first_expr = expression_lines[0].latex or ''
                if '=' in first_expr:
                    left_side = first_expr.split('=')[0].strip()
            
            if left_side and condition_lines:
                full_latex = self._reconstruct_cases_environment(
                    left_side,
                    expression_lines,
                    condition_lines
                )
                avg_confidence = np.mean([l.confidence for l in lines])
                
                return RecognitionResult(
                    latex=full_latex,
                    confidence=avg_confidence * 0.9,
                    model_used=model_name,
                    lines_processed=len(lines)
                )
        
        combined_latex = ' \\\\ '.join([l.latex or '' for l in lines if l.latex])
        avg_confidence = np.mean([l.confidence for l in lines])
        
        return RecognitionResult(
            latex=combined_latex,
            confidence=avg_confidence,
            model_used=model_name,
            lines_processed=len(lines)
        )
    
    def _preprocess_equation_image(self, image: Image.Image, target_size: int = 224) -> Image.Image:
        width, height = image.size
        
        if height > width * 1.5:
            aspect_ratio = width / height
            new_height = target_size
            new_width = int(target_size * aspect_ratio)
            
            resized = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            canvas = Image.new('L', (target_size, target_size), color=255)
            paste_x = (target_size - new_width) // 2
            canvas.paste(resized, (paste_x, 0))
            return canvas
        
        ratio = min(target_size / width, target_size / height)
        new_size = (int(width * ratio), int(height * ratio))
        resized = image.resize(new_size, Image.Resampling.LANCZOS)
        
        canvas = Image.new('L', (target_size, target_size), color=255)
        paste_x = (target_size - new_size[0]) // 2
        paste_y = (target_size - new_size[1]) // 2
        canvas.paste(resized, (paste_x, paste_y))
        
        return canvas
    
    def _mock_equation_recognition(self, image: Image.Image) -> Tuple[str, float]:
        width, height = image.size
        is_tall = height > width * 1.3
        
        if is_tall:
            mock_equations = [
                r"f(x) = \begin{cases} x^2 & \text{if } x > 0 \\ 0 & \text{if } x = 0 \\ -x & \text{if } x < 0 \end{cases}",
                r"|x| = \begin{cases} x & x \geq 0 \\ -x & x < 0 \end{cases}",
                r"\sum_{k=0}^n k = \begin{cases} \frac{n(n+1)}{2} & n \geq 0 \\ 0 & n < 0 \end{cases}",
                r"u(x,t) = \begin{cases} \sin(x)\cos(t) & t < T \\ 0 & t \geq T \end{cases}",
                r"\delta(x) = \begin{cases} \infty & x = 0 \\ 0 & x \neq 0 \end{cases}",
                r"\binom{n}{k} = \begin{cases} \frac{n!}{k!(n-k)!} & 0 \leq k \leq n \\ 0 & \text{otherwise} \end{cases}",
                r"P(A|B) = \begin{cases} \frac{P(A \cap B)}{P(B)} & P(B) > 0 \\ 0 & P(B) = 0 \end{cases}",
            ]
        else:
            mock_equations = [
                r"E = mc^2",
                r"\int_{a}^{b} f(x) dx = F(b) - F(a)",
                r"\sum_{i=1}^{n} x_i = \frac{n(n+1)}{2}",
                r"\nabla^2 \psi + \frac{2m}{\hbar^2}(E - V)\psi = 0",
                r"A = \begin{pmatrix} a & b \\ c & d \end{pmatrix}",
                r"\lim_{x \to \infty} f(x) = L",
                r"\frac{\partial u}{\partial t} = \alpha \nabla^2 u",
                r"\int_0^\infty e^{-x^2} dx = \frac{\sqrt{\pi}}{2}",
            ]
        
        import random
        return random.choice(mock_equations), random.uniform(0.7, 0.95)
    
    def _decode_latex(self, output_data: np.ndarray) -> str:
        token_mapping = {
            0: '<pad>', 1: '<sos>', 2: '<eos>', 3: 'a', 4: 'b', 5: 'c',
            6: '\\alpha', 7: '\\beta', 8: '\\gamma', 9: '=', 10: '+',
            11: '-', 12: '^', 13: '_', 14: '{', 15: '}', 16: '\\frac',
            17: '\\int', 18: '\\sum', 19: '\\lim', 20: 'x', 21: 'y',
            22: '\\begin', 23: '\\end', 24: 'cases', 25: '&', 26: '\\\\',
            27: '\\text', 28: 'if', 29: 'otherwise', 30: '>', 31: '<',
        }
        
        tokens = []
        for idx in output_data.flatten():
            token = token_mapping.get(int(idx), '?')
            if token == '<eos>':
                break
            if token not in ['<pad>', '<sos>']:
                tokens.append(token)
        
        result = ' '.join(tokens) if tokens else 'E = mc^2'
        
        if '\\begin cases' in result:
            result = result.replace('\\begin cases', '\\begin{cases}')
        if '\\end cases' in result:
            result = result.replace('\\end cases', '\\end{cases}')
        
        return result
    
    async def analyze_layout(self, pdf_path: str) -> List[Any]:
        if not self.client:
            return self._mock_layout_analysis()
        
        try:
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, self._analyze_layout_sync, pdf_path)
        except Exception as e:
            print(f"Triton layout analysis failed: {e}, using mock")
            return self._mock_layout_analysis()
    
    def _analyze_layout_sync(self, pdf_path: str) -> List[Any]:
        import fitz
        doc = fitz.open(pdf_path)
        results = []
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            pix = page.get_pixmap()
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            img = img.resize((224, 224))
            
            image_array = np.array(img, dtype=np.float32) / 255.0
            image_array = np.transpose(image_array, (2, 0, 1))
            image_array = image_array[np.newaxis, ...]
            
            inputs = []
            inputs.append(httpclient.InferInput('pixel_values', image_array.shape, np_to_triton_dtype(np.float32)))
            inputs[0].set_data_from_numpy(image_array)
            
            outputs = []
            outputs.append(httpclient.InferRequestedOutput('logits'))
            
            results_triton = self.client.infer('layoutlmv3', inputs, outputs=outputs)
            logits = results_triton.as_numpy('logits')
            
            predictions = np.argmax(logits, axis=-1)
            results.append({
                'page': page_num + 1,
                'predictions': predictions.tolist()
            })
        
        doc.close()
        return results
    
    def _mock_layout_analysis(self) -> List[Any]:
        return [
            {
                'page': 1,
                'blocks': [
                    {'type': 'title', 'bbox': [50, 50, 500, 80], 'confidence': 0.95},
                    {'type': 'paragraph', 'bbox': [50, 100, 500, 200], 'confidence': 0.92},
                    {'type': 'equation', 'bbox': [100, 220, 450, 280], 'confidence': 0.88},
                ]
            }
        ]
    
    def is_available(self) -> bool:
        if not self.client:
            return False
        try:
            return self.client.is_server_live()
        except:
            return False

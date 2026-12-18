# LLM Temperature and Top-p Explained

- **Category**: LLM Engineering
- **Difficulty**: beginner
- **Learning Objective**: Understand how temperature and top-p control randomness and diversity in LLM text generation.

## Technical Explanation
In an llm, temperature and top-p are decoding hyperparameters explained as tools to shape token selection probability. Temperature scales logits before the softmax function: higher temperature flattens the probability distribution, increasing randomness, while lower temperature sharpens it, favoring high-probability tokens. Top-p, also called nucleus sampling, selects the smallest set of tokens whose cumulative probability exceeds p, effectively truncating the low-probability tail. Together these parameters let engineers tune the trade-off between creativity and determinism in generated text.

## Key Concepts
- llm temperature sampling controls randomness in token selection
- top-p nucleus sampling explained as a cumulative probability cutoff

## Official References
- [OpenAI API Reference - Chat Completions](https://platform.openai.com/docs/api-reference/chat/create)
- [Hugging Face Transformers - Text Generation Strategies](https://huggingface.co/docs/transformers/main_classes/text_generation)

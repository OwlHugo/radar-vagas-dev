# Lambda container image for the weekly collect (build context: repository root).
FROM public.ecr.aws/lambda/python:3.13-arm64
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR ${LAMBDA_TASK_ROOT}
COPY pyproject.toml uv.lock README.md ./
COPY radar ./radar
COPY config ./config
COPY eval ./eval
RUN uv export --frozen --no-dev --no-hashes -o requirements.txt \
 && uv pip install --system --no-cache -r requirements.txt . boto3
COPY infra/aws/handler.py ./
CMD ["handler.handler"]

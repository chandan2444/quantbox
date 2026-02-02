# Layer 1: The Base OS (Python 3.9 Slim version - small & fast)
FROM python:3.9-slim

# Layer 2: Set environment variables (Keeps Python from generating .pyc files)
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Layer 3: Set the working directory inside the container
WORKDIR /app

# Layer 4: Copy the shopping list and install dependencies
# We do this BEFORE copying the code to use Docker's "Cache" (Speed boost!)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Layer 5: Copy the actual code
COPY . .

# Layer 6: The default command to run
CMD ["python", "src/main.py"]

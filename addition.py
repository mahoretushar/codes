def add_numbers(a, b):
    """
    Function to add two numbers
    
    Args:
        a: First number
        b: Second number
    
    Returns:
        Sum of a and b
    """
    return a + b

# Get input from user
try:
    num1 = float(input("Enter the first number: "))
    num2 = float(input("Enter the second number: "))
    
    # Calculate sum
    result = add_numbers(num1, num2)
    
    # Display result
    print(f"The sum of {num1} and {num2} is: {result}")
    
except ValueError:
    print("Please enter valid numbers!")

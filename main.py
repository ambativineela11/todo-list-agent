from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional
from models import User, Task, TaskStatus, SessionLocal
from langchain.agents import AgentExecutor, create_structured_chat_agent
from langchain.memory import ConversationBufferMemory
from langchain import hub
from langchain_core.tools import StructuredTool
from dotenv import load_dotenv
from langchain_groq import ChatGroq


load_dotenv()

app = FastAPI()

# Dependency to get DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Pydantic models for database operations
class UserCreate(BaseModel):
    username: str
    mobile: str

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    status: Optional[TaskStatus] = TaskStatus.TODO

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[TaskStatus] = None

# Database operations (unchanged)
def register_user(db: Session, username: str, mobile: str):
    if db.query(User).filter(User.username == username).first():
        raise ValueError("Username already exists")
    user = User(username=username, mobile=mobile)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

def get_user(db: Session, username: str):
    return db.query(User).filter(User.username == username).first()

def create_task(db: Session, user_id: int, title: str, description: str = None):
    task = Task(title=title, description=description, user_id=user_id)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task

def update_task_status(db: Session, task_id: int, user_id: int, status: TaskStatus):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == user_id).first()
    if not task:
        raise ValueError("Task not found")
    task.status = status
    db.commit()
    return task

def delete_user(db: Session, user_id: int):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ValueError("User not found")
    db.delete(user)
    db.commit()
    return {"message": f"User {user_id} deleted"}

def delete_users(db: Session, user_ids: list[int]):
    db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
    db.commit()
    return {"message": f"Deleted {len(user_ids)} users"}

def get_user_tasks(db: Session, user_id: int, status: TaskStatus = None):
    query = db.query(Task).filter(Task.user_id == user_id)
    if status:
        query = query.filter(Task.status == status)
    return query.all()

def remove_tasks(db: Session, user_id: int, task_id: Optional[int] = None):
    if task_id:
        task = db.query(Task).filter(Task.id == task_id, Task.user_id == user_id).first()
        if not task:
            raise ValueError("Task not found")
        db.delete(task)
        db.commit()
        return task
    else:
        tasks = db.query(Task).filter(Task.user_id == user_id).all()
        for task in tasks:
            db.delete(task)
        db.commit()
        return tasks

# Pydantic models for tool arguments
class RegisterUserArgs(BaseModel):
    username: str = Field(description="Unique username for the new user")
    mobile: str = Field(description="Mobile number of the user")

class AddTaskArgs(BaseModel):
    username: str = Field(description="Username of the task owner")
    title: str = Field(description="Title of the task")
    description: Optional[str] = Field(None, description="Optional task description")

class UpdateTaskStatusArgs(BaseModel):
    username: str = Field(description="Username of the task owner")
    task_id: int = Field(description="ID of the task to update")
    status: TaskStatus = Field(description="New status for the task")

class ListTasksArgs(BaseModel):
    username: str = Field(description="Username of the task owner")
    status: Optional[TaskStatus] = Field(None, description="Optional status filter")

class RemoveTasksArgs(BaseModel):
    username: str = Field(description="Username of the task owner")
    task_id: Optional[int] = Field(None, description="Optional task ID to remove")

class DeleteUserArgs(BaseModel):
    user_id: int = Field(description="ID of the user to delete")

class DeleteUsersArgs(BaseModel):
    user_ids: list[int] = Field(description="List of user IDs to delete")

class ListAllUsersArgs(BaseModel):
    pass

class GetUserArgs(BaseModel):
    username: str = Field(description="Username of the user to get")

# Structured Tools
def setup_tools(db):
    def register_user_tool(username: str, mobile: str):
        """Register a new user with username and mobile number"""
        try:
            user = register_user(db, username, mobile)
            return f"User {user.username} registered successfully with ID {user.id}"
        except Exception as e:
            return f"Error: {str(e)}"

    def add_task_tool(username: str, title: str, description: str = None):
        """Add a new task for a user with title and optional description"""
        user = get_user(db, username)
        if not user:
            return f"Error: User {username} not found"
        task = create_task(db, user.id, title, description)
        return f"Task '{task.title}' added with ID {task.id}"

    def update_task_status_tool(username: str, task_id: int, status: TaskStatus):
        """Update the status of a specific task"""
        user = get_user(db, username)
        if not user:
            return f"Error: User {username} not found"
        try:
            task = update_task_status(db, task_id, user.id, status)
            return f"Task {task.id} status updated to {task.status}"
        except Exception as e:
            return f"Error: {str(e)}"

    def list_tasks_tool(username: str, status: TaskStatus = None):
        """List all tasks for a user, optionally filtered by status"""
        user = get_user(db, username)
        if not user:
            return f"Error: User {username} not found"
        
        tasks = get_user_tasks(db, user.id, status)
        
        if not tasks:
            return f"No tasks found{' with status ' + status.value if status else ''}"
            
        return "\n".join([
            f"Task {t.id}: {t.title} ({t.status.value})" + 
            (f"\n  Description: {t.description}" if t.description else "")
            for t in tasks
        ])

    def remove_tasks_tool(username: str, task_id: int = None):
        """Remove a specific task by ID"""
        user = get_user(db, username)
        if not user:
            return f"Error: User {username} not found"
        
        remove_tasks(db, user.id, task_id)
            
        return "Removed all the tasks succesfully"

    def delete_user_tool(user_id: int):
        """Delete a user by ID"""
        try:
            delete_user(db, user_id)
            return f"User {user_id} deleted"
        except Exception as e:
            return f"Error: {str(e)}"

    def delete_users_tool(user_ids: list[int]):
        """Delete multiple users by IDs"""
        try:
            delete_users(db, user_ids)
            return f"Deleted {len(user_ids)} users"
        except Exception as e:
            return f"Error: {str(e)}"

    def list_all_users_tool():
        """List all registered users"""
        users = db.query(User).all()
        if not users:
            return "No users found"
        return "\n".join([f"User {u.id}: {u.username}" for u in users])

    def get_user_tool(username: str):
        """Get user details by username"""
        user = get_user(db, username)
        if not user:
            return f"Error: User {username} not found"
        return f"User {user.id}: {user.username}"

    return [
        StructuredTool.from_function(
            func=register_user_tool,
            name="register_user",
            description="Register a new user with username and mobile number",
            args_schema=RegisterUserArgs,
        ),
        StructuredTool.from_function(
            func=add_task_tool,
            name="add_task",
            description="Add a new task for a user with title and optional description",
            args_schema=AddTaskArgs,
        ),
        StructuredTool.from_function(
            func=update_task_status_tool,
            name="update_task_status",
            description="Update the status of a specific task",
            args_schema=UpdateTaskStatusArgs,
        ),
        StructuredTool.from_function(
            func=list_tasks_tool,
            name="list_tasks",
            description="List all tasks for a user, optionally filtered by status",
            args_schema=ListTasksArgs,
        ),
        StructuredTool.from_function(
            func=remove_tasks_tool,
            name="remove_tasks",
            description="Remove a specific task by ID",
            args_schema=RemoveTasksArgs,
        ),
        StructuredTool.from_function(
            func=delete_user_tool,
            name="delete_user",
            description="Delete a user by ID",
            args_schema=DeleteUserArgs,
        ),
        StructuredTool.from_function(
            func=delete_users_tool,
            name="delete_users",
            description="Delete multiple users by IDs",
            args_schema=DeleteUsersArgs,
        ),
        StructuredTool.from_function(
            func=list_all_users_tool,
            name="list_all_users",
            description="List all registered users",
            args_schema=ListAllUsersArgs,
        ),
        StructuredTool.from_function(
            func=get_user_tool,
            name="get_user_by_username",
            description="Get user details by username",
            args_schema=GetUserArgs,
        )
    ]

# Agent setup
def create_agent(db):
    llm = ChatGroq(model='llama-3.3-70b-versatile')
    tools = setup_tools(db)
    
    prompt = hub.pull("hwchase17/structured-chat-agent")
    
    memory = ConversationBufferMemory(memory_key="chat_history", return_messages=True)
    
    agent = create_structured_chat_agent(
        llm=llm,
        tools=tools,
        prompt=prompt
    )

    agent_executor = AgentExecutor.from_agent_and_tools(
        agent=agent,
        tools=tools,
        memory=memory,
        handle_parsing_errors=True,
        verbose=True
    )
    return agent_executor

# API Endpoint
class ChatRequest(BaseModel):
    message: str
    username: Optional[str] = None

@app.post("/talk-with-agent")
async def talk_with_agent(request: ChatRequest, db: Session = Depends(get_db)):
    agent_executor = create_agent(db)
    
    try:
        if request.username:
            response = agent_executor.invoke({
                "input": f"Username: {request.username}. User says: {request.message}"
            })
        else:
            response = agent_executor.invoke({"input": request.message})
            
        return {"response": response.get("output", response)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Test endpoints (unchanged)
@app.post("/test/register")
def test_register(user: UserCreate, db: Session = Depends(get_db)):
    return register_user(db, user.username, user.mobile)

@app.get("/test/tasks/{username}")
def test_get_tasks(username: str, status: Optional[TaskStatus] = None, db: Session = Depends(get_db)):
    user = get_user(db, username)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return get_user_tasks(db, user.id, status)